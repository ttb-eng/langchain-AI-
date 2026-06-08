from fastapi import APIRouter
from fastapi.responses import JSONResponse
from datetime import timedelta
import os
import logging
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)
router = APIRouter()


def _get_oss_client():
    """惰性初始化 OSS 客户端，避免无凭证时阻塞服务启动"""
    try:
        import alibabacloud_oss_v2 as oss

        credentials_provider = oss.credentials.EnvironmentVariableCredentialsProvider()
        cfg = oss.config.load_default()
        cfg.credentials_provider = credentials_provider
        cfg.region = 'cn-beijing'
        return oss.Client(cfg)
    except Exception as e:
        logger.warning(f"OSS 客户端初始化失败: {e}")
        return None


OSS_ENDPOINT = os.getenv("OSS_ENDPOINT", "oss-cn-beijing.aliyuncs.com")
OSS_BUCKET = os.getenv("OSS_BUCKET")


@router.get("/oss/presign")
def presign_upload_url(filename: str):
    client = _get_oss_client()
    if client is None:
        return JSONResponse({"error": "OSS 服务未配置"}, status_code=503)

    if not OSS_BUCKET:
        return JSONResponse({"error": "OSS Bucket 未配置"}, status_code=503)

    content_type_map = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "gif": "image/gif",
        "webp": "image/webp",
    }
    ext = filename.split(".")[-1].lower() if "." in filename else "jpg"
    content_type = content_type_map.get(ext, "application/octet-stream")

    import alibabacloud_oss_v2 as oss
    pre_result = client.presign(oss.PutObjectRequest(
        bucket=OSS_BUCKET,
        key=filename,
        content_type=content_type,
    ), expires=timedelta(seconds=3600))

    return {
        "uploadUrl": pre_result.url.strip('"'),
        "contentType": content_type,
        "accessUrl": f"https://{OSS_BUCKET}.{OSS_ENDPOINT}/{filename}"
    }
