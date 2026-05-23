# app/services/vendor_edi_service.py

import os
import json
import re
from jinja2 import Environment, FileSystemLoader, TemplateNotFound, StrictUndefined, TemplateError
from pathlib import Path

from app.utils.logging_utils import get_logger

logger = get_logger(__name__)


class VendorEDIService:
    def __init__(self):
        # Base path where your .j2 templates live (absolute path)
        tmpl_env = os.getenv("TEMPLATE_PATH")
        if tmpl_env:
            base = Path(tmpl_env).expanduser()
            try:
                base = base.resolve()
            except Exception:
                base = base.absolute()
        else:
            # Default to the repo root's templates directory
            base = Path(__file__).resolve().parents[2] / "templates"
        self.template_base_path = str(base)
        logger.debug("Using template base path: %s", self.template_base_path)

        # Load vendor_config.json
        self.vendor_config = self._load_vendor_config()

        # Jinja environment
        self.env = Environment(
            loader=FileSystemLoader(self.template_base_path),
            trim_blocks=True,
            lstrip_blocks=True,
            undefined=StrictUndefined   # will raise if a variable is missing
        )

    def _load_vendor_config(self) -> dict:
        config_path = os.path.join(self.template_base_path, "vendor_config.json")
        try:
            with open(config_path) as f:
                config_content = f.read()

            # Substitute environment variables in the config
            config_content = self._substitute_env_vars(config_content)

            return json.loads(config_content)
        except Exception as e:
            logger.error("Failed to load vendor config: %s", e, exc_info=True)
            return {}

    def _substitute_env_vars(self, content: str) -> str:
        """
        Substitute environment variables in the format ${VAR_NAME} with their values.
        """
        import re

        def replace_env_var(match):
            var_name = match.group(1)
            env_value = os.getenv(var_name)
            if env_value is None:
                logger.warning("Environment variable %s not found, keeping placeholder", var_name)
                return match.group(0)  # Return original placeholder
            return env_value

        # Pattern to match ${VAR_NAME}
        pattern = r'\$\{([^}]+)\}'
        return re.sub(pattern, replace_env_var, content)

    def generate_edi(self, vendor: str, edi_type: str, context: dict, template_path: str) -> str:
        """
        Renders the chosen template with a provided context.
        """
        logger.info("Generating EDI for vendor=%s, type=%s", vendor, edi_type)
        if not template_path:
            raise ValueError(f"Missing template for vendor={vendor}, type={edi_type}")

        # 2) Load template
        try:
            template = self.env.get_template(template_path)
            logger.debug("Loaded template: %s", template_path)
        except TemplateNotFound:
            logger.error("Template not found: %s", template_path)
            raise

        # 3) Prepare segment_count placeholder
        context.setdefault("se", {})["segment_count"] = 0

        # 4) First render to count segments
        try:
            rendered_once = template.render(context)
            logger.debug(rendered_once)
        except TemplateError as te:
            logger.error("TemplateError during first render: %s", te, exc_info=True)
            logger.debug("Context at failure: %s", context)
            raise

        # 5) Count tilde ('~') as segment delimiter
        real_count = rendered_once.count("~") - 4
        logger.info("Calculated segment count: %d", real_count)

        # 6) Second render with real segment count
        context["se"]["segment_count"] = real_count
        try:
            final = template.render(context)

            segs = final.split('~')
            cleaned = []
            for seg in segs:
                seg = seg.strip()
                if not seg:
                    continue
                # remove any trailing element separators
                seg = re.sub(r'\*+$', '', seg)
                cleaned.append(seg + '~')
            final_edi = "\n".join(cleaned)
        except TemplateError as te:
            logger.error("TemplateError during final render: %s", te, exc_info=True)
            raise

        logger.info("Successfully generated EDI for vendor=%s, type=%s", vendor, edi_type)
        return final_edi
