# Runbook: Inventory service timeouts / retry storms

**Symptoms:** Elevated latency on checkout, `ConnectionTimeout` or
`RetryError` raised from `inventory_client.py`, downstream 5xx spikes.

**Likely cause:** Inventory service is degraded and retry logic (e.g.
newly added retry loops) amplifies load instead of backing off, causing a
retry storm.

**Immediate mitigation:**
1. Check inventory-service dashboards for latency/error spikes.
2. Temporarily disable or reduce retry attempts / add exponential backoff.
3. Enable circuit breaker if available.

**Root-cause fix:** Add jittered exponential backoff and a circuit breaker
around the inventory client instead of naive fixed retries.

**Owner:** checkout-platform team
