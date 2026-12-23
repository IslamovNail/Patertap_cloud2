# DynamoDB: 4 tables + demo seed data from data/*.json

locals {
  listing_strings  = ["id", "title", "city", "district", "type", "university", "available_from", "description", "created_at", "title_kk", "title_en", "description_kk", "description_en"]
  listing_numbers  = ["price", "rooms", "area_m2", "walk_min"]
  listing_bools    = ["furnished", "pets", "internet", "utilities_included"]
  roommate_strings = ["id", "name", "gender", "city", "sleep", "cleanliness", "social", "bio", "bio_kk", "bio_en", "created_at"]
  roommate_numbers = ["budget"]
  roommate_bools   = ["smoking", "pets"]

  seed_listings  = { for l in jsondecode(file("${var.seed_dir}/listings.json")) : l.id => l if var.seed_demo_data }
  seed_roommates = { for r in jsondecode(file("${var.seed_dir}/roommates.json")) : r.id => r if var.seed_demo_data }
}

resource "aws_dynamodb_table" "listings" {
  name                        = "${var.name_prefix}-listings"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "id"
  deletion_protection_enabled = var.deletion_protection

  attribute {
    name = "id"
    type = "S"
  }
  attribute {
    name = "city"
    type = "S"
  }
  attribute {
    name = "price"
    type = "N"
  }

  # Filter "city + price range" is answered by a Query instead of a full Scan
  global_secondary_index {
    name            = "city-price-index"
    hash_key        = "city"
    range_key       = "price"
    projection_type = "ALL"
  }

  point_in_time_recovery {
    enabled = var.enable_pitr
  }
}

resource "aws_dynamodb_table" "roommates" {
  name                        = "${var.name_prefix}-roommates"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "id"
  deletion_protection_enabled = var.deletion_protection

  attribute {
    name = "id"
    type = "S"
  }

  point_in_time_recovery {
    enabled = var.enable_pitr
  }
}

resource "aws_dynamodb_table" "inquiries" {
  name                        = "${var.name_prefix}-inquiries"
  billing_mode                = "PAY_PER_REQUEST"
  hash_key                    = "listing_id"
  range_key                   = "created_at"
  deletion_protection_enabled = var.deletion_protection

  attribute {
    name = "listing_id"
    type = "S"
  }
  attribute {
    name = "created_at"
    type = "S"
  }

  # personal data (name, contact) is deleted automatically after 90 days
  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }

  point_in_time_recovery {
    enabled = var.enable_pitr
  }
}

# Counters for rate limiting (AI quota protection); rows expire by TTL
resource "aws_dynamodb_table" "usage" {
  name         = "${var.name_prefix}-usage"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"

  attribute {
    name = "pk"
    type = "S"
  }

  ttl {
    attribute_name = "expires_at"
    enabled        = true
  }
}

resource "aws_dynamodb_table_item" "listing" {
  for_each   = local.seed_listings
  table_name = aws_dynamodb_table.listings.name
  hash_key   = aws_dynamodb_table.listings.hash_key

  item = jsonencode(merge(
    { for k in local.listing_strings : k => { S = tostring(each.value[k]) } },
    { for k in local.listing_numbers : k => { N = tostring(each.value[k]) } },
    { for k in local.listing_bools : k => { BOOL = each.value[k] } },
  ))
}

resource "aws_dynamodb_table_item" "roommate" {
  for_each   = local.seed_roommates
  table_name = aws_dynamodb_table.roommates.name
  hash_key   = aws_dynamodb_table.roommates.hash_key

  item = jsonencode(merge(
    { for k in local.roommate_strings : k => { S = tostring(each.value[k]) } },
    { for k in local.roommate_numbers : k => { N = tostring(each.value[k]) } },
    { for k in local.roommate_bools : k => { BOOL = each.value[k] } },
    { languages = { L = [for code in each.value.languages : { S = code }] } },
  ))
}
