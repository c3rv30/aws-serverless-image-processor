from aws_cdk import (
    Stack,
    Duration,
    RemovalPolicy,
    CfnOutput,
    aws_s3 as s3,
    aws_dynamodb as dynamodb,
    aws_lambda as _lambda,
    aws_s3_notifications as s3n
)
from constructs import Construct


class ImageProcessorStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # 1. DynamoDB
        table = dynamodb.Table(self, "ImageMetadataTable",
                               partition_key=dynamodb.Attribute(name="imageId", type=dynamodb.AttributeType.STRING),
                               billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
                               removal_policy=RemovalPolicy.DESTROY
                               )

        # 2. Source Bucket
        source_bucket = s3.Bucket(self, "SourceBucket",
                                  removal_policy=RemovalPolicy.DESTROY,
                                  auto_delete_objects=True,
                                  cors=[s3.CorsRule(
                                      allowed_methods=[s3.HttpMethods.PUT, s3.HttpMethods.POST],
                                      allowed_origins=["*"],
                                      allowed_headers=["*"]
                                  )]
                                  )

        # 3. Destination Bucket
        processed_bucket = s3.Bucket(self, "ProcessedBucket",
                                     removal_policy=RemovalPolicy.DESTROY,
                                     auto_delete_objects=True
                                     )

        # 4. Lambda Layer
        pillow_layer = _lambda.LayerVersion(self, "PillowLayer",
                                            code=_lambda.Code.from_asset("layers/pillow"),
                                            compatible_runtimes=[_lambda.Runtime.PYTHON_3_9],
                                            description="Wrapper with Pillow library for image processing"
                                            )

        # 5. Lambda Function
        processing_lambda = _lambda.Function(self, "ImageProcessorFn",
                                             runtime=_lambda.Runtime.PYTHON_3_9,
                                             handler="handler.main",
                                             code=_lambda.Code.from_asset("src"),
                                             layers=[pillow_layer],
                                             environment={
                                                 "TABLE_NAME": table.table_name,
                                                 "PROCESSED_BUCKET_NAME": processed_bucket.bucket_name
                                             },
                                             timeout=Duration.seconds(30)
                                             )

        # 6. Add Permissions
        source_bucket.grant_read(processing_lambda)
        processed_bucket.grant_write(processing_lambda)
        table.grant_write_data(processing_lambda)

        # 7. Trigger
        source_bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED,
            s3n.LambdaDestination(processing_lambda)
        )

        # Outputs
        CfnOutput(self, "SourceBucketName", value=source_bucket.bucket_name)
        CfnOutput(self, "ProcessedBucketName", value=processed_bucket.bucket_name)
