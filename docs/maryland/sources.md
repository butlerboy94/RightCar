# Maryland sources

Official sources for every Maryland fee and requirement in `backend/apps/mva_guide/fixtures/maryland_v1.json`. CLAUDE.md section 10 rule: every fee and requirement needs a source URL and an effective date, no source, no rule. The database enforces it too: a `FeeRule` or `Requirement` without a source URL, title, and quote can't be saved.

## How these were checked

- **Checked on:** 2026-09-24, during build step 6.
- **Sources:** only official pages. That means the Maryland MVA (`mva.maryland.gov`), the Maryland General Assembly (`mgaleg.maryland.gov`), and, for the federal odometer rule, the eCFR (`ecfr.gov`).
- **Status of every rule:** `sourced`, not `reviewed`. Each rule stores the supporting text in `source_quote`. Most of those quotes were pulled from the pages by an automated fetch that extracts text, not copied by hand. The HB 251 fiscal note and 49 CFR 580.17 are exceptions: their text was extracted directly. So a person still needs to open each source, confirm the quote and the rule match it, and then set `verification_status` to `reviewed` in Django Admin.
- **Open questions:** anything uncertain is in the rule's `notes` as a `TODO(verify)`, and in CLAUDE.md section 18.

## Sources

| Source | Used for |
|---|---|
| [MVA: Excise Tax](https://mva.maryland.gov/title-registration/fees-payment-options/excise-tax) | 6.5% excise tax, $640 minimum basis, notarized VR-181 wording, active-duty exemption |
| [MVA bulletin: New Vehicle Registration Fees and Term](https://mva.maryland.gov/your-mva-guide/businesses/bulletins-businesses/new-vehicle-registration-fees-and-term) | 6.5% rate and $200 title fee both effective July 1, 2025 (HB 352, Chapter 604 of 2025); excise tax uses the acquisition or contract date |
| [MVA: Fees and Payment Options](https://mva.maryland.gov/title-registration/fees-payment-options) | Title fee $200; passenger car registration $120.50 / $125.50 / $191.50 by shipping weight; plate transfer $15; temporary registration $50. "Fees effective as of September 1, 2025." |
| [MVA: Titling a Vehicle Bought from a Private Party](https://mva.maryland.gov/title-registration/title-vehicle/private-party-purchase) | Documents to bring (VR-005 and the rest), title and register at the same time, branch or mail |
| [MVA: Buying a Vehicle](https://mva.maryland.gov/title-registration/buying-selling-or-gifting-vehicle/buying-vehicle) | Maryland insurance required before registering |
| [MVA: Selling a Vehicle](https://mva.maryland.gov/title-registration/buying-selling-or-gifting-vehicle/selling-vehicle) | Seller removes and returns plates; recommended bill of sale contents |
| [MVA: Maryland Safety Inspections](https://mva.maryland.gov/title-registration/vehicle-emissions-safety-inspections/safety-inspections) | Inspection required before titling, 90-day certificate, MSP-licensed stations, 30-day temporary registration |
| [MVA: Vehicle Emissions Inspection (VEIP)](https://mva.maryland.gov/title-registration/vehicle-emissions-safety-inspections/vehicle-emissions-inspection) | 14 VEIP jurisdictions, exemptions (1995 and older, diesel, electric), new owner notice about four months after registration |
| [MVA: Transfer of License Plates](https://mva.maryland.gov/about-mva/pages/info/27300/27300-56t.aspx) | When a buyer can move their own plates to the car |
| [HB 251 (2026) Fiscal and Policy Note](https://mgaleg.maryland.gov/2026RS/fnotes/bil_0001/hb0251.pdf) and [bill page](https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/hb0251?ys=2026RS) | Current-law excise valuation rules (seven-year threshold, "$500 below retail value" notarized bill of sale rule), and their repeal: Chapter 118 of 2026, approved April 14, 2026, effective October 1, 2026 (cross-file SB 125, Chapter 119) |
| [49 CFR 580.17](https://www.ecfr.gov/current/title-49/subtitle-B/chapter-V/part-580/section-580.17) | Odometer disclosure exemptions: model year 2010 and older exempt after 10 years, 2011 and newer after 20 years |

## Findings that affect the product

- **The notarized bill of sale (VR-181) requirement ends October 1, 2026.** Until then, for a car under seven years old sold for more than $500 below book value, the MVA taxes the book value unless the buyer brings the MVA's own notarized VR-181. RightCar's e-signed bill of sale is not that form. The checklist shows this step (as optional, since RightCar can't know the book value) only when the buyer titles before October 1, 2026.
- **The excise tax is judged by the sale (contract) date, and fees by the titling date.** The rules engine models this per rule with `effective_date_basis`. The pre-July 2025 6.0% rate isn't loaded, so an older sale date raises an error instead of guessing.
- **The MVA's recommended bill of sale contents** are "Vehicle information, Sale price, Date of sale, Names and signatures of buyer and seller" (Selling a Vehicle page). RightCar's bill of sale template includes all of them.
- **Plates stay with the seller,** so a buyer without plates of their own can't drive the car home legally until it's registered, or until they get a temporary registration.
