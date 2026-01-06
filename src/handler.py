import json
import urllib.parse
import boto3
import os
import uuid
from datetime import datetime
from PIL import Image
import io

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')


def main(event, context):
    print("Event received:", json.dumps(event))

    try:
        # 1. Event Details
        record = event['Records'][0]
        source_bucket = record['s3']['bucket']['name']
        file_key = urllib.parse.unquote_plus(record['s3']['object']['key'])

        # Simple validation: Avoid infinite loops (although we use distinct buckets, it's good practice)
        if "thumbnail-" in file_key:
            print("The file is already a thumbnail. Ignoring.")
            return

        print(f"Downloading: {file_key} from {source_bucket}")

        # 2. Download the original image to memory
        response = s3.get_object(Bucket=source_bucket, Key=file_key)
        image_content = response['Body'].read()

        # 3. Processing with Pillow
        with Image.open(io.BytesIO(image_content)) as img:
            # Resize (Thumbnail max 300x300 maintaining an aspect ratio)
            img.thumbnail((300, 300))

            # Save the processed image to a memory buffer (as if it were a file)
            buffer = io.BytesIO()
            # We convert to RGB in case it is a PNG with transparency and we want to save as JPEG.
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")

            img.save(buffer, format="JPEG")
            buffer.seek(0)  # Rewind the buffer to the beginning to read it

            processed_key = f"thumbnail-{file_key}"
            processed_bucket = os.environ['PROCESSED_BUCKET_NAME']

            # 4. Upload the processed image to the second bucket
            s3.put_object(
                Bucket=processed_bucket,
                Key=processed_key,
                Body=buffer,
                ContentType='image/jpeg'
            )
            print(f"Thumbnail uploaded to: {processed_bucket}/{processed_key}")

            # 5. Save metadata in DynamoDB
            table = dynamodb.Table(os.environ['TABLE_NAME'])
            item = {
                'imageId': file_key,
                'original_bucket': source_bucket,
                'processed_bucket': processed_bucket,
                'status': 'RESIZED',
                'timestamp': datetime.utcnow().isoformat()
            }
            table.put_item(Item=item)

        return {
            'statusCode': 200,
            'body': json.dumps(f'Successfully resized {file_key}')
        }

    except Exception as e:
        print(f"Error processing image: {str(e)}")
        raise e
