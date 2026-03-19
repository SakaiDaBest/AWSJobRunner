import boto3
import json

sqs = boto3.client('sqs', region_name='ap-southeast-1')

QUEUE_URL = "https://sqs.ap-southeast-1.amazonaws.com/116066778375/job-queue"

message_body = {
    'task': 'resize_image',
    'payload': {
        'url': "https://external-content.duckduckgo.com/iu/?u=https%3A%2F%2Fstatic.zerochan.net%2FTohsaka.Rin.full.2844362.png&f=1&nofb=1&ipt=d32bfd5767e835514d1cb465ac612e082514e05d03733ee99efb18101a94ea4c",
        'width': 800
    }
}

response = sqs.send_message(
    QueueUrl=QUEUE_URL,
    MessageBody=json.dumps(message_body)
)

print(f"Sent message ID: {response['MessageId']}")
