# Shared caches

A product page caches a translated title. PHP and Rust will share the store during rollout. Record a synthetic product's key, serialized value, expiry and revision. Include every dimension that changes the result, such as locale, storefront and product ID.

## Test both directions

1. Warm the entry in PHP and read it in Rust. Count database reads to distinguish a cache hit from a successful fallback.
2. Clear only the disposable fixture's entries. Warm in Rust and read in PHP.
3. Request another locale, then another storefront with the same product ID. Each caller should receive the correct title.
4. With a controlled clock, read just before and just after expiry. Track the new expiry after a hit to distinguish sliding and fixed lifetimes.

Repeat for a missing product that becomes available. Check whether the original application caches misses and how a new product invalidates that result.

## Reproduce a stale fill

Pause reader A after it obtains title version 7 from storage and before it populates the cache. Writer B commits version 8 and completes its normal invalidation. Resume A, then start reader C.

If the application's rule is immediate visibility after invalidation, C must see version 8. If it permits bounded staleness, advance the clock through that bound and verify recovery. Use explicit test barriers so the order is repeatable.

If only warm reads differ, inspect the key components, serialization and TTL units. If a stale value reappears after invalidation, trace which revision the delayed writer published. A version check must cover the write itself to prevent another change between checking and setting.
