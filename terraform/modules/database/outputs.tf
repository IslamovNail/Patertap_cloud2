output "table_names" {
  description = "Table names by role"
  value = {
    listings  = aws_dynamodb_table.listings.name
    roommates = aws_dynamodb_table.roommates.name
    inquiries = aws_dynamodb_table.inquiries.name
    usage     = aws_dynamodb_table.usage.name
  }
}

output "table_arns" {
  description = "ARNs of tables and their indexes (for the Lambda IAM policy)"
  value = [
    aws_dynamodb_table.listings.arn,
    "${aws_dynamodb_table.listings.arn}/index/*",
    aws_dynamodb_table.roommates.arn,
    aws_dynamodb_table.inquiries.arn,
    aws_dynamodb_table.usage.arn,
  ]
}

output "seeded_items" {
  description = "Number of demo items loaded"
  value       = length(local.seed_listings) + length(local.seed_roommates)
}
