"""docparser - local document classification, ID extraction and parsing pipeline."""
__version__ = "2.0.0"

from docparser.config import PipelineConfig  # noqa: E402
from docparser.models import PipelineResult  # noqa: E402
from docparser.pipeline import DocumentPipeline  # noqa: E402

__all__ = ["DocumentPipeline", "PipelineConfig", "PipelineResult", "__version__"]
