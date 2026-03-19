import boto3
import json
import os
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

sqs = boto3.client('sqs')
QUEUE_URL = os.environ.get('QUEUE_URL')

def lambda_handler(event, context):
    logger.info(f"Received event: {json.dumps(event)}") 
    
    try:
        # Check if this is an API Gateway request
        if 'body' in event and event['body']:
            body_str = event['body']
            
            # API Gateway sometimes encodes the body
            if event.get('isBase64Encoded', False):
                import base64
                body_str = base64.b64decode(body_str).decode('utf-8')
                
            body = json.loads(body_str)
            
            sqs.send_message(
                QueueUrl=QUEUE_URL,
                MessageBody=json.dumps(body)
            )
            return {
                'statusCode': 202, 
                'headers': {'Content-Type': 'application/json'},
                'body': json.dumps({'message': 'Job queued'})
            }
        
        # Check if this is an SQS Trigger (backup path)
        elif 'Records' in event:
            for record in event['Records']:
                logger.info(f"Routing job: {record['body']}")
            return {'statusCode': 200, 'body': 'ok'}

    except Exception as e:
        logger.error(f"Error: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps({'error': str(e)})
        }
            
    return {'statusCode': 400, 'body': json.dumps({'error': 'Unsupported event source'})}
