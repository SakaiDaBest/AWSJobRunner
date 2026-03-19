import boto3
import json
import time
import os
import uuid
import logging
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)

sqs = boto3.client('sqs', region_name='ap-southeast-1')
s3 = boto3.client('s3', region_name='ap-southeast-1')
dynamodb = boto3.resource('dynamodb', region_name='ap-southeast-1')

QUEUE_URL = os.environ.get('QUEUE_URL')
BUCKET_NAME = os.environ.get('BUCKET_NAME', 'job-runner-results-116066778375')
TABLE_NAME = os.environ.get('TABLE_NAME', 'job-status')
table = dynamodb.Table(TABLE_NAME)

def process_job(job_data):
    """
    Main business logic for processing tasks.
    """
    job_id = job_data.get('job_id', str(uuid.uuid4()))
    task = job_data.get('task', 'unknown_task')
    
    logger.info(f"🚀 Starting Job {job_id} | Task: {task}")
    
    if task == 'crash_me':
        logger.error(f"❌ POISON PILL DETECTED: Manual crash triggered for job {job_id}")
        raise Exception("Simulated processing failure for DLQ validation")
    
    time.sleep(2) 
    
    result_payload = {
        'job_id': job_id,
        'status': 'SUCCESS',
        'output': f"Processed {task} at scale",
        'finished_at': datetime.utcnow().isoformat()
    }
    
    s3.put_object(
        Bucket=BUCKET_NAME,
        Key=f"results/{job_id}.json",
        Body=json.dumps(result_payload)
    )
    
    table.put_item(Item={
        'job_id': job_id,
        'task': task,
        'status': 'completed',
        'updated_at': datetime.utcnow().isoformat(),
        's3_path': f"s3://{BUCKET_NAME}/results/{job_id}.json"
    })
    
    logger.info(f"✅ Job {job_id} completed and persisted successfully.")

def main():
    if not QUEUE_URL:
        logger.error("FATAL: QUEUE_URL environment variable not set.")
        return

    logger.info(f"Worker online. Polling: {QUEUE_URL}")

    while True:
        try:
            response = sqs.receive_message(
                QueueUrl=QUEUE_URL,
                MaxNumberOfMessages=1,
                WaitTimeSeconds=20,
                AttributeNames=['ApproximateReceiveCount']
            )

            if 'Messages' in response:
                for message in response['Messages']:
                    receipt_handle = message['ReceiptHandle']
                    try:
                        body = json.loads(message['Body'])
                        
                        process_job(body)
                        
                        sqs.delete_message(
                            QueueUrl=QUEUE_URL,
                            ReceiptHandle=receipt_handle
                        )
                    except Exception as e:
                        logger.error(f"⚠️ Failed processing message: {e}")
            else:
                pass

        except Exception as e:
            logger.error(f"Critical error in main loop: {e}")
            time.sleep(5) 

if __name__ == "__main__":
    main()
