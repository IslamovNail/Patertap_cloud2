output "url" {
  description = "Public HTTPS URL of the application"
  value       = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "distribution_id" {
  description = "CloudFront distribution id"
  value       = aws_cloudfront_distribution.site.id
}

output "bucket_name" {
  description = "Private S3 bucket with the static site"
  value       = aws_s3_bucket.site.bucket
}
