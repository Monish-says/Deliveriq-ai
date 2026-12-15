# DeliverIQ AI — Evidence-Backed Operations Recommendations

All findings below are derived directly from parameterized PostgreSQL aggregations over the 500,000 historical order records (`app/database/repository.py`) and validation error/shift analysis (`artifacts/festival_shift_report.json`). **Observed statistical associations are reported as operational correlations, not proven causal effects.**

---

## 1. Multi-Order Batching & Rider Workload Limits
- **Observed Evidence:** Orders assigned to couriers carrying **4 active orders** average **`51.45 min`** (`85.72%` ≥ 35 min delay rate across `11,130` orders), compared to **`27.99 min`** (`24.01%` delay rate across `206,649` orders) for single-order trips — an association of **`+23.46 min`**. Three-order batches average **`42.71 min`** (`65.62%` delay rate).
- **Operational Recommendation:** Enforce dynamic batching caps (max 2 concurrent orders) whenever `traffic_level` reaches `High` or `Jam`, or when predicted delivery duration exceeds `30 min`.

## 2. Peak-Hour Capacity & Kitchen Prep Buffering
- **Observed Evidence:** Peak windows (`12:00–14:59` and `19:00–22:59`, `283,240` orders) average **`35.86 min`** (`45.20%` delay rate) compared to **`29.09 min`** (`26.95%` delay rate) off-peak (`216,760` orders).
- **Operational Recommendation:** Pre-stage standby couriers 45 minutes prior to lunch/dinner peaks and surface restaurant-specific peak preparation buffers at customer checkout.

## 3. High-Delay Zone Rebalancing
- **Observed Evidence:** Zone delay rates diverge substantially across geographies (e.g., `Bengaluru - Semi-Urban` experiences a **`51.8%` delay rate** at `38.1 min` average across `473` orders, while congested metropolitan hubs during `Jam` traffic average `43.59 min` with `65.77%` delay rate).
- **Operational Recommendation:** Reallocate flexible courier zones toward outer Semi-Urban boundaries and dense metro corridors during peak traffic hours, prioritizing orders above 7 km for motorcycle fleets over slower vehicles.

## 4. Slow-Preparation Restaurant Dispatch Alignment
- **Observed Evidence:** Specific high-prep kitchens (e.g., `SYN-MYS-RES0527` averaging `21.8 min` prep across `181` orders, `SYN-CHEN-RES0072` averaging `21.35 min` actual prep and `42.08 min` total duration) account for persistent pickup bottlenecks.
- **Operational Recommendation:** Shift courier dispatch triggers from order acceptance to kitchen-prep-complete minus travel-to-restaurant lead time for kitchens averaging >18 minutes preparation.

## 5. Festival-Period Operating Strategy
- **Observed Evidence:** Festival orders (`66,392` historical records) exhibit a **`50.24 min`** mean duration (`86.67%` delayed ≥35 min, `72.7%` High/Jam traffic) vs `30.27 min` normal (`29.73%` delayed). Under synthetic extreme festival stress, validation MAE degrades from `3.38 min` to `10.13 min` (`+6.75 min` drift).
- **Operational Recommendation:**
  1. Activate zone-targeted courier surge incentives 2 hours ahead of major evening festival windows (`Holi`, `Diwali`, `Christmas/New Year`).
  2. Widen customer-facing ETA intervals to the calibrated upper P85 uncertainty band during active festivals.
  3. Restrict long-distance (>12 km) multi-stop order stacking during festival `Jam` windows.
