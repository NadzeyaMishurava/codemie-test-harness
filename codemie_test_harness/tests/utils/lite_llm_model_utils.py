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
"""

import uuid
from dataclasses import dataclass

import requests

from codemie_test_harness.tests import VERIFY_SSL
from codemie_test_harness.tests.utils.credentials_manager import CredentialsManager
from codemie_test_harness.tests.utils.logger_util import setup_logger

logger = setup_logger(__name__)

# (connect, read) seconds for one LiteLLM admin call.
_REQUEST_TIMEOUT = (10, 30)

# Name and label prefixes of a disposable model. The label has no "(Autotest)" suffix,
# so `LlmModelStatusUtils.pick_autotest_models` never picks one for a status test.
DISPOSABLE_MODEL_NAME_PREFIX = "retire-test-"
DISPOSABLE_MODEL_LABEL_PREFIX = "Retire Test "


# CodeMie model types a disposable model can have (LiteLLM `model_info.mode`).
DISPOSABLE_MODEL_TYPES = ("chat", "embedding", "audio_transcription")


@dataclass(frozen=True)
class DisposableModel:
    """A model the test added to LiteLLM: CodeMie base name, label and type, and its LiteLLM id."""

    base_name: str
    label: str
    model_id: str
    model_type: str = "chat"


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
    ) -> str:
        """Add a model of `model_type` with no real backend; returns its LiteLLM model id.

        LiteLLM does not call the provider when a model is added, so the fake route
        is accepted. CodeMie does not see the model until its model list is reloaded
        (`LlmModelStatusUtils.wait_until_model_loaded`).
        """
        if model_type not in DISPOSABLE_MODEL_TYPES:
            raise ValueError(f"Unsupported disposable model type: {model_type}")
        body = {
            "model_name": name,
            "litellm_params": {
                "model": f"openai/{name}",
                "api_key": "sk-not-a-real-key",
                "api_base": "https://example.invalid/v1",
            },
            "model_info": {
                "label": label,
                "mode": model_type,
                "litellm_provider": "openai",
                "enabled": True,
                "supports_image_generation": supports_image_generation,
                "input_cost_per_token": 1e-9,
                "output_cost_per_token": 1e-9,
            },
        }
        model_id = self._post("/model/new", body)["model_id"]
        logger.info(
            f"Added disposable {model_type} model {name} to LiteLLM (id {model_id})"
        )
        return model_id

    def delete_model(self, model_id: str) -> None:
        """Delete a model from LiteLLM by its LiteLLM model id."""
        self._post("/model/delete", {"id": model_id})
        logger.info(f"Deleted model {model_id} from LiteLLM")


def add_disposable_model(
    lite_llm: LiteLLMModelUtils,
    status_utils,
    model_type: str = "chat",
    supports_image_generation: bool = False,
) -> DisposableModel:
    """Add a disposable model of `model_type` to LiteLLM and wait until CodeMie lists it as Enabled.

    `status_utils` is the `LlmModelStatusUtils` of the admin client. When CodeMie does
    not pick the model up in time, the model is deleted from LiteLLM again and the
    error is raised.
    """
    name, label = new_disposable_model_names()
    model_id = lite_llm.add_model(name, label, model_type, supports_image_generation)
    model = DisposableModel(
        base_name=name, label=label, model_id=model_id, model_type=model_type
    )
    try:
        status_utils.wait_until_model_loaded(name, model_type)
    except BaseException:
        remove_disposable_model(lite_llm, status_utils, model)
        raise
    return model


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
