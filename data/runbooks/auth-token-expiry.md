# Runbook: Auth service token expiry storms

**Symptoms:** Spike in `401 Unauthorized` responses across multiple
services simultaneously, users forcibly logged out.

**Likely cause:** Clock skew on auth nodes, or a JWT signing key rotation
that wasn't propagated to all verifying services in time.

**Immediate mitigation:**
1. Verify signing key rollout reached 100% of verifier instances.
2. Extend token grace period temporarily if skew is confirmed.

**Root-cause fix:** Automate key rotation propagation checks before
marking a rotation complete.

**Owner:** identity team
