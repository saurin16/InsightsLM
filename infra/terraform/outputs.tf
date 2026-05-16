output "gcs_bucket_name" {
  value = google_storage_bucket.documents.name
}

output "vector_search_index_id" {
  value = google_vertex_ai_index.insightslm.id
}

output "vector_search_endpoint_id" {
  value = google_vertex_ai_index_endpoint.insightslm.id
}

