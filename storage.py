
import json
import os
import logging
from typing import Any, Dict
import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

class S3Storage:

    
    def __init__(self):
        self.s3 = boto3.client('s3')
        self.bucket = os.environ.get('DATA_LAKE_BUCKET', 'local-mock-bucket')

    def save_json(self, path: str, data: Dict[str, Any]) -> None:

        try:
            self.s3.put_object(
                Bucket=self.bucket,
                Key=path,
                Body=json.dumps(data, ensure_ascii=False),
                ContentType='application/json'
            )
            logger.info(f"JSON guardado en S3: {path}")
        except Exception as e:
            logger.error(f"Error al guardar JSON en S3 ({path}): {e}")
            raise

    def save_file(self, path: str, file_content: bytes, content_type: str = 'application/pdf') -> None:

        try:
            self.s3.put_object(
                Bucket=self.bucket,
                Key=path,
                Body=file_content,
                ContentType=content_type
            )
            logger.info(f"Archivo guardado en S3: {path}")
        except Exception as e:
            logger.error(f"Error al guardar archivo en S3 ({path}): {e}")
            raise


    def bronze_job_path(self, job_id: str) -> str:
        return f"bronze/jobs/{job_id}/request_payload.json"

    def bronze_api_path(self, job_id: str, country_code: str, api_name: str) -> str:
        return f"bronze/jobs/{job_id}/countries/{country_code}/{api_name}_raw.json"

    def silver_path(self, job_id: str, country_code: str) -> str:
        return f"silver/jobs/{job_id}/countries/{country_code}/country_summary.json"

    def golden_path(self, job_id: str, filename: str) -> str:
        return f"golden/jobs/{job_id}/{filename}"

    def error_path(self, job_id: str, country_code: str) -> str:
        return f"errors/jobs/{job_id}/countries/{country_code}/error.json"