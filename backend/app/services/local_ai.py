import json
import logging
import httpx
from app.core.config import get_settings

logger = logging.getLogger(__name__)


class LocalAIGateway:
    def get_client_config(self):
        settings = get_settings()
        return {
            "url": settings.local_ai_url,
            "model": settings.local_ai_model,
            "timeout": settings.local_ai_timeout,
            "use_local_ai": settings.use_local_ai,
        }

    def is_available(self) -> bool:
        cfg = self.get_client_config()
        if not cfg["use_local_ai"]:
            return False
        return self.health_check()

    def health_check(self) -> bool:
        cfg = self.get_client_config()
        try:
            # Perform a short GET request to the local AI service health/tags endpoint
            response = httpx.get(f"{cfg['url']}/api/tags", timeout=1.0)
            return response.status_code == 200
        except Exception as e:
            logger.debug(f"Local AI health check failed: {e}")
            return False

    def rewrite_public_post(self, input_text: str, locale: str, category: str) -> str | None:
        """D1: NOT APPROVED for runtime use.
        Phase 11D-D0.6 manual review (6/15 pass, 8 needs_revision, 1 blocked)
        confirmed rewrite_public_post is NOT runtime-ready.
        Do not call from preview/publish paths. This helper exists for
        historical/eval context only.
        """
        if not input_text:
            return input_text

        cfg = self.get_client_config()
        prompt = (
            f"You are a helpful assistant. You must rewrite the given text of a lost or found post description "
            f"to be polite, clear, descriptive, and completely free of any personal identifying information (PII). "
            f"Keep the language natural and write in the language requested by the locale.\n"
            f"Category: {category}\n"
            f"Locale: {locale}\n"
            f"Text to rewrite:\n\"\"\"\n{input_text}\n\"\"\"\n\n"
            f"You MUST output your response as a JSON object with a single key \"rewritten_text\". "
            f"Do not include any other explanations, markdown wrappers, or keys."
        )

        try:
            payload = {
                "model": cfg["model"],
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.0
                },
                "format": "json"
            }
            response = httpx.post(
                f"{cfg['url']}/api/generate",
                json=payload,
                timeout=cfg["timeout"]
            )
            if response.status_code != 200:
                logger.error(f"Local AI generate returned status {response.status_code}")
                return None

            data = response.json()
            raw_response = data.get("response", "")
            res_json = json.loads(raw_response)
            return res_json.get("rewritten_text")
        except Exception as e:
            logger.error(f"Local AI rewrite_public_post failed: {e}")
            return None

    def detect_soft_pii(self, input_text: str, locale: str) -> dict | None:
        """D1: NOT APPROVED for runtime use.
        Phase 11D-D0.6 manual review (6/15 pass, 8 needs_revision, 1 blocked)
        confirmed detect_soft_pii is NOT runtime-ready.
        Do not call from preview/publish paths. This helper exists for
        historical/eval context only.
        """
        if not input_text:
            return {"contains_pii": False, "pii_items": []}

        cfg = self.get_client_config()
        prompt = (
            f"You are a security assistant. Analyze the given text for any personal identifying information (PII) "
            f"that might be sensitive, such as: room numbers, class names, specific address, Zalo or Facebook links, "
            f"specific names or identifiers not covered by basic regex.\n"
            f"Locale: {locale}\n"
            f"Text to analyze:\n\"\"\"\n{input_text}\n\"\"\"\n\n"
            f"You MUST output your response as a JSON object with two keys:\n"
            f"- \"contains_pii\": a boolean indicating if any PII was detected.\n"
            f"- \"pii_items\": a list of strings representing the detected PII items.\n"
            f"Do not include any other explanations or keys."
        )

        try:
            payload = {
                "model": cfg["model"],
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.0
                },
                "format": "json"
            }
            response = httpx.post(
                f"{cfg['url']}/api/generate",
                json=payload,
                timeout=cfg["timeout"]
            )
            if response.status_code != 200:
                logger.error(f"Local AI detect_soft_pii returned status {response.status_code}")
                return None

            data = response.json()
            raw_response = data.get("response", "")
            return json.loads(raw_response)
        except Exception as e:
            logger.error(f"Local AI detect_soft_pii failed: {e}")
            return None

    def suggest_category(self, input_text: str, locale: str) -> str | None:
        if not input_text:
            return None

        cfg = self.get_client_config()
        valid_categories = ["student_card", "wallet", "phone", "key", "electronics", "vehicle_related", "other"]

        prompt = (
            f"You are an assistant. Classify the following text into exactly one of the categories: "
            f"{', '.join(valid_categories)}.\n"
            f"Locale: {locale}\n"
            f"Text to classify:\n\"\"\"\n{input_text}\n\"\"\"\n\n"
            f"You MUST output your response as a JSON object with a single key \"category\". "
            f"The category value must be one of the listed categories. Do not include any other explanations or keys."
        )

        try:
            payload = {
                "model": cfg["model"],
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.0
                },
                "format": "json"
            }
            response = httpx.post(
                f"{cfg['url']}/api/generate",
                json=payload,
                timeout=cfg["timeout"]
            )
            if response.status_code != 200:
                logger.error(f"Local AI suggest_category returned status {response.status_code}")
                return None

            data = response.json()
            raw_response = data.get("response", "")
            res_json = json.loads(raw_response)
            suggested = res_json.get("category")
            if suggested in valid_categories:
                return suggested
            return None
        except Exception as e:
            logger.error(f"Local AI suggest_category failed: {e}")
            return None


local_ai_gateway = LocalAIGateway()
