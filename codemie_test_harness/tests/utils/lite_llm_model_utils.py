# Copyright 2026 EPAM Systems, Inc. (“EPAM”)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Disposable models added to and removed from the LiteLLM proxy.

Retiring a model is irreversible, so the retirement tests never retire a model the
stand keeps. They add a throwaway model to LiteLLM, make CodeMie load it, retire it
(or try to), and delete it from LiteLLM afterwards. A model is a chat, embedding or
audio_transcription model: CodeMie takes its type from LiteLLM's `model_info.mode`.

The model has no real backend (its API base does not resolve), so a test must never
chat with it: only catalog, status and retire flows work. CodeMie keeps the status
row of a model by base name even after the model is gone, so every disposable model
gets a new random name and a name is never reused.

A disposable model is also a catalog price the test owns: CLI Analytics prices a
session of the model at the prices LiteLLM reports for it. Pass `ModelPrices` to set
them, and `change_disposable_model_price` to change them; no other test reads the
model, so this is safe in parallel. CodeMie prices with the model list of whichever
instance does the work, so both wait until every instance serves the price
(`LlmModelStatusUtils.wait_until_price_served`).
"""

import time
import uuid
from dataclasses import dataclass, replace

import requests

from codemie_test_harness.tests import VERIFY_SSL
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)

# (connect, read) seconds for one LiteLLM admin call.
_REQUEST_TIMEOUT = (10, 30)

# A LiteLLM replica other than the one that added a model lists it only after its next
# sync with the database, so a model counts as listed after this many reads in a row.
CONSISTENT_LISTING_READS = 5
LISTING_TIMEOUT = 120
LISTING_INTERVAL = 2.0

# Name and label prefixes of a disposable model. The label has no "(Autotest)" suffix,
# so `LlmModelStatusUtils.pick_autotest_models` never picks one for a status test.
DISPOSABLE_MODEL_NAME_PREFIX = "retire-test-"
DISPOSABLE_MODEL_LABEL_PREFIX = "Retire Test "


# CodeMie model types a disposable model can have (LiteLLM `model_info.mode`).
DISPOSABLE_MODEL_TYPES = ("chat", "embedding", "audio_transcription")


@dataclass(frozen=True)
class ModelPrices:
    """USD per token of a disposable model.

    CodeMie prices a model only when it has both an input and an output rate. A cache
    rate left as None is not sent; CodeMie then prices that kind at the input rate, and
    one-hour cache writes at the `cache_write` rate when there is one.
    """

    input: float = 1e-9
    output: float = 1e-9
    cache_read: float | None = None
    cache_write: float | None = None
    cache_write_1h: float | None = None

    def rates(self) -> dict[str, float]:
        """The LiteLLM price keys; a cache rate left as None is left out."""
        prices = {
            "input_cost_per_token": self.input,
            "output_cost_per_token": self.output,
            "cache_read_input_token_cost": self.cache_read,
            "cache_creation_input_token_cost": self.cache_write,
            "cache_creation_input_token_cost_above_1hr": self.cache_write_1h,
        }
        return {key: value for key, value in prices.items() if value is not None}


# The prices of a disposable model whose test does not care about cost.
DEFAULT_MODEL_PRICES = ModelPrices()


@dataclass(frozen=True)
class DisposableModel:
    """A model the test added to LiteLLM: CodeMie base name, label and type, its LiteLLM id and prices."""

    base_name: str
    label: str
    model_id: str
    model_type: str = "chat"
    prices: ModelPrices = DEFAULT_MODEL_PRICES


def new_disposable_model_names() -> tuple[str, str]:
    """A fresh (base name, label) pair for a disposable model; never used before."""
    suffix = uuid.uuid4().hex[:12]
    return (
        f"{DISPOSABLE_MODEL_NAME_PREFIX}{suffix}",
        f"{DISPOSABLE_MODEL_LABEL_PREFIX}{suffix}",
    )


class LiteLLMModelUtils:
    """Adds and deletes models through the LiteLLM admin API (master key)."""

    def __init__(self):
        self._url = CredentialsManager.get_parameter("LITE_LLM_URL")
        self._api_key = CredentialsManager.get_parameter("LITE_LLM_KEY")

    def _post(self, path: str, body: dict) -> dict:
        response = requests.post(
            f"{self._url}{path}",
            headers={"Authorization": f"Bearer {self._api_key}"},
            json=body,
            verify=VERIFY_SSL,
            timeout=_REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        return response.json()

    def add_model(
        self,
        name: str,
        label: str,
        model_type: str = "chat",
        supports_image_generation: bool = False,
        prices: ModelPrices = DEFAULT_MODEL_PRICES,
    ) -> str:
        """Add a model of `model_type` with no real backend at `prices`; returns its LiteLLM model id.

        LiteLLM does not call the provider when a model is added, so the fake route
        is accepted. CodeMie does not see the model until its model list is reloaded
        (`LlmModelStatusUtils.wait_until_model_loaded`).

        The prices go into `litellm_params`: LiteLLM 1.113.7 drops price keys sent in the
        `model_info` of a new model, and reports those of `litellm_params` there instead.
        """
        if model_type not in DISPOSABLE_MODEL_TYPES:
            raise ValueError(f"Unsupported disposable model type: {model_type}")
        body = {
            "model_name": name,
            "litellm_params": {
                "model": f"openai/{name}",
                "api_key": "sk-not-a-real-key",
                "api_base": "https://example.invalid/v1",
                **prices.rates(),
            },
            "model_info": {
                "label": label,
                "mode": model_type,
                "litellm_provider": "openai",
                "enabled": True,
                "supports_image_generation": supports_image_generation,
            },
        }
        model_id = self._post("/model/new", body)["model_id"]
        logger.info(
            f"Added disposable {model_type} model {name} to LiteLLM (id {model_id})"
        )
        return model_id

    def _lists(self, name: str) -> bool:
        """Whether the LiteLLM replica that answers lists the model."""
        response = requests.get(
            f"{self._url}/model/info",
            headers={"Authorization": f"Bearer {self._api_key}"},
            verify=VERIFY_SSL,
            timeout=_REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        return any(model["model_name"] == name for model in response.json()["data"])

    def wait_until_listed(self, name: str) -> None:
        """Wait until LiteLLM lists a new model on `CONSISTENT_LISTING_READS` reads in a row.

        For a model CodeMie must find on its own, without a reload. A failed read counts
        as not listed. Raises a TimeoutError after `LISTING_TIMEOUT` seconds.
        """
        deadline = time.monotonic() + LISTING_TIMEOUT
        streak = 0
        while time.monotonic() < deadline:
            try:
                streak = streak + 1 if self._lists(name) else 0
            except requests.RequestException as e:
                logger.warning(f"LiteLLM model list not read: {e}")
                streak = 0
            if streak >= CONSISTENT_LISTING_READS:
                return
            time.sleep(LISTING_INTERVAL)
        raise TimeoutError(f"LiteLLM does not list {name} after {LISTING_TIMEOUT} s")

    def delete_model(self, model_id: str) -> None:
        """Delete a model from LiteLLM by its LiteLLM model id."""
        self._post("/model/delete", {"id": model_id})
        logger.info(f"Deleted model {model_id} from LiteLLM")


def add_disposable_model(
    lite_llm: LiteLLMModelUtils,
    status_utils,
    model_type: str = "chat",
    supports_image_generation: bool = False,
    prices: ModelPrices | None = None,
) -> DisposableModel:
    """Add a disposable model of `model_type` to LiteLLM and wait until CodeMie lists it as Enabled.

    `status_utils` is the `LlmModelStatusUtils` of the admin client. With `prices`, the
    model costs them and the call also waits until every CodeMie instance serves them
    (`wait_until_price_served`), so a session ingested next is priced at them whichever
    instance prices it. Without, it costs `DEFAULT_MODEL_PRICES` and only the listing is
    waited for. When CodeMie does not pick the model up in time, the model is deleted
    from LiteLLM again and the error is raised.
    """
    name, label = new_disposable_model_names()
    model_id = lite_llm.add_model(
        name,
        label,
        model_type,
        supports_image_generation,
        prices or DEFAULT_MODEL_PRICES,
    )
    model = DisposableModel(
        base_name=name,
        label=label,
        model_id=model_id,
        model_type=model_type,
        prices=prices or DEFAULT_MODEL_PRICES,
    )
    try:
        status_utils.wait_until_model_loaded(name, model_type)
        if prices is not None:
            status_utils.wait_until_price_served(
                name, prices.input, prices.output, model_type
            )
    except BaseException:
        remove_disposable_model(lite_llm, status_utils, model)
        raise
    return model


def change_disposable_model_price(
    lite_llm: LiteLLMModelUtils,
    status_utils,
    model: DisposableModel,
    prices: ModelPrices,
) -> DisposableModel:
    """Give a disposable model new prices and wait until every CodeMie instance serves them.

    Returns the model with its new LiteLLM id: keep it, since teardown must delete that
    id. LiteLLM's update endpoints differ between versions, so the model is deleted and
    added again under the same name, label and type, with only the calls `add_model`
    and `delete_model` already make; CodeMie sees the same model at a new price. Meant
    for chat models: an image generation flag is not carried over.

    CodeMie's admin list shows only the input and output rates, so they must change:
    otherwise an instance still at the old prices would pass the wait. When the new
    model is not served in time, it is deleted again and the error is raised; the
    model then no longer exists in LiteLLM.
    """
    if (prices.input, prices.output) == (model.prices.input, model.prices.output):
        raise ValueError(
            "Change the input or the output rate: CodeMie shows only those two, so a "
            "change of the cache rates alone cannot be waited for"
        )
    lite_llm.delete_model(model.model_id)
    model_id = lite_llm.add_model(
        model.base_name, model.label, model.model_type, prices=prices
    )
    changed = replace(model, model_id=model_id, prices=prices)
    try:
        status_utils.wait_until_price_served(
            model.base_name, prices.input, prices.output, model.model_type
        )
    except BaseException:
        remove_disposable_model(lite_llm, status_utils, changed)
        raise
    return changed


def remove_disposable_model(
    lite_llm: LiteLLMModelUtils, status_utils, model: DisposableModel
) -> None:
    """Delete a disposable model from LiteLLM and wait until CodeMie no longer lists it.

    Best effort, for fixture teardown: the delete is always tried, and a failure of
    the delete or of the wait is logged as an error instead of raised, so it never
    hides the result of the test.
    """
    try:
        lite_llm.delete_model(model.model_id)
    except Exception as e:
        logger.error(
            f"Failed to delete disposable model {model.base_name} "
            f"(LiteLLM id {model.model_id}) from LiteLLM: {e}"
        )
        return
    try:
        status_utils.wait_until_model_unloaded(model.base_name, model.model_type)
    except Exception as e:
        logger.error(
            f"Disposable model {model.base_name} was deleted from LiteLLM but "
            f"CodeMie still lists it: {e}"
        )
