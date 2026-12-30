# RaahiFin — Trip expenses & transport finance

**Har safar ka financial saathi.**

RaahiFin is a runnable, original Streamlit proof of concept for small and mid-sized Indian transport businesses. It connects trip expense management, operational financial intelligence and embedded finance in one platform.

**Problem statement:** A transport owner needs timely visibility and control over driver spending. Drivers often face unexpected roadside expenses and may personally fund legitimate payments while invoices, receipts and reimbursements are handled manually. Transport businesses also need working capital, but their operating performance may not be captured in a single structured financial record.

**Proposed solution:** Digitize the full trip expense lifecycle, use captured evidence and historical expenses to highlight risks and budget needs, and convert the operational record into an indicative credit-readiness profile. Connect transport owners to onboarded banks and NBFCs through consent-based enquiry routing. RaahiFin is the platform intermediary in this prototype, not the lender or payment service.

## Product overview

| Phase | Problem solved | Implemented functionality |
|---|---|---|
| 1 · Fleet Expense Management | Expense visibility and emergency liquidity | Trips and budgets, trip wallet, routine and unbilled expenses, proof uploads, OCR/QR extraction, emergency funding, self-fund reimbursements, approvals, reconciliation and audit |
| 2 · Fleet Financial Intelligence | Explain spending patterns, unusual expenses and upcoming cost needs | Vehicle/driver filters, cost per km, rule-based fraud signals, historical expense outliers, merchant intelligence, comparable-trip cost guidance and predictive budget scenarios |
| 3 · Fleet Embedded Finance | Connect operating history with relevant finance products | Fleet credit readiness, working capital EMI, freight bill discounting, fuel credit, owner consent, partner matching, lender review, offer management, simulated disbursement and repayment |

## Four roles, one connected ecosystem

The Transport Owner takes over all former finance administration responsibilities. Only these four active roles exist in the current application:

| Role | Workspace and permissions |
|---|---|
| Transport Owner | All three product phases for their own business. Manage trips and driver accounts, approve or reject funding, review reimbursements, reconcile, view intelligence, submit finance enquiries, consent to sharing, provide documents, accept/decline offers and track financing. |
| Driver | Assigned trips and own accounts only. View trip balance, submit expenses and evidence, raise emergency requests, request reimbursement, view decisions and payment records. No owner analytics or lending workspace. |
| OurAdmin | RaahiFin internal platform operations. Onboard financial partners, view enquiry queue across businesses, route owner-authorized enquiries to an eligible active partner, monitor simulated portfolios and commercial economics. |
| Lender | Institution-specific assigned enquiries only. Review permitted profiles/documents, request additional documentation, record indicative terms or declines, simulate disbursements and collections, monitor portfolio and profile. |

There is no separate finance administrator workspace or role selector. Public signup creates Transport Owner accounts only. Owners can create linked Driver accounts; OurAdmin handles financial partner onboarding. The login determines the workspace automatically, without a sidebar or role-switcher.

### Conceptual architecture and journeys

```text
Driver                     Transport Owner
  | requests / evidence          | approves / funds / reconciles
  +----------------------------->|
                                 |
                                 v
                   Fleet expense and trip ledger
                                 |
                                 v
                    Financial intelligence & budget
                                 |
                                 v
                   Indicative fleet credit readiness
                                 |
                     Owner submits enquiry + consent
                                 |
                                 v
                     OurAdmin matches one lender
                                 |
                                 v
              Lender reviews + requests document
                                 |
                      Owner supplies document
                                 |
                                 v
                 Indicative offer → Owner decision
                                 |
                                 v
               Simulated disbursement & repayment
```

All four workspaces share a Streamlit UI, application services and a local SQLite database. Transport records are scoped to the signed-in organization and driver; lending access is scoped to the assigned institution and owner consent. OurAdmin may reroute a declined enquiry to another eligible lender; the previous lender loses future access to it. The public landing page uses static illustrations, including both journeys and the four role workspaces, and never reads private records.

## Enterprise visual refresh — light financial workspace

The public landing page, authentication forms, Transport Owner, Driver, OurAdmin and Lender screens share a single RaahiFin visual system. The design takes general inspiration from the publicly visible PropClue landing and search pages (light surfaces, restrained teal accents, crisp typography and strong information hierarchy), while retaining RaahiFin's original brand, layouts, role flows and finance-specific content.

- **Typography:** Locally bundled Inter. Native Streamlit base size is 16 px and the CSS root is 16 px. The previous one-point type enlargement has been removed across custom headings, tabs, controls, captions, and scores; small labels retain a 12 px readability floor. Financial totals, risk/credit scores, headings and filter labels are prominent and bold, while explanatory text is regular-weight. Charts use 13 px base labels and 12 px axis labels, and tables retain 40 px rows. Navigation card spacing and color treatment are unchanged.
- **Surfaces and photography:** cool grey/off-white page canvas, white cards, light borders and restrained shadows. The public hero uses the supplied Indian freight driver and teal truck photograph in a wide right-side introduction with an elongated, near-viewport-height photographic panel, a lighter gradient concentrated behind the copy, and an unobscured photo toward the right. The illustrative workspace occupies the left pane. Each signed-in role has its own full-viewport, fixed photographic workspace background: Transport Owner (fleet yard), Driver (roadside trip operations), OurAdmin (logistics control centre) and Lender (financial partner consultation). The four role images are AI-generated editorial illustrations; they do not depict actual customers or institutions. All five JPEGs are bundled in `static/backgrounds/`, served locally with no external image requests. A light gradient wash provides contrast across the entire signed-in canvas while the compact brand strip leaves more space for data. Data tables, forms, charts, cards and navigation stay on opaque surfaces. The role photograph persists while scrolling between sections; responsive gradient overlays preserve legibility and print styles remove photograph backgrounds. The login form remains focused and uncluttered.
- **Primary actions:** high-contrast deep teal (#08796F), white text, rounded corners, hover, focus and disabled states. Hold is amber and reject is red-outline in the approval screens; both remain deliberate native Streamlit actions.
- **Navigation:** top-level phase and portal cards are separate tinted tiles with 18 px desktop gaps, deeper solid selected colors and bold titles. Subtabs have their own raised card surfaces, 12 px gaps, visible borders and a surrounding tinted navigation rail. Expense Management uses mint, Financial Intelligence soft blue, and Embedded Finance soft lavender. Selected subtabs have a stronger border and inset accent line; content begins after a 24 px gap. Nested ledger navigation is visually separate from its parent workstream.
- **Ledger & Reconciliation:** its four inner views use distinct active tints: Payment Ledger (mint), Expense Ledger (blue), Trip Reconciliation (green) and Audit Trail (lavender). The filter panels have a subtle blue-green fill, a visible top border, white input fields and dark labels. The selected-trip filter has a green tint, and the intelligence filters have blue accents.
- **Financial highlights:** selected totals and remaining balances use mint highlights; open work uses amber, and high-risk signals use rose/red with text labels. Expense risk and Fleet Credit Readiness remain large text scores, independent of chart dimensions.
- **Accessibility and responsive layout:** keyboard focus, text contrast checks, multiline controls, small-screen multiline tab wrapping, and locally hosted regular, bold and italic WOFF Inter assets (SIL Open Font License) under `static/fonts/`. No external font CDN.

**Deployed Streamlit tab compatibility:** A live check on Streamlit Cloud found that its React Aria navigation renders tabs as `div[role="tab"]` rather than BaseWeb's `button[role="tab"]`. The shared stylesheet now styles the stable ARIA role, including active, hover and keyboard-focus states, and replaces the React Aria selection underline and baseline with the card treatment. Both implementations remain native Streamlit tabs; no navigation logic or data workflows were replaced.

Keep `static/`, `.streamlit/config.toml` and `ui.css` together when upgrading. Restart Streamlit from the application directory after replacing the configuration, then refresh the browser at normal zoom. No database schema, transactional calculations, role permissions or payment/lending simulation workflows were changed by this visual refresh. The login/signup entry now explicitly resets the retained authentication form selection when navigating from the landing page. Source-level theme tests check the palette and scoped states; validate runtime layout in your installed Streamlit version.

## Upgrade an existing installation

The product is now called **RaahiFin**, with the RF monogram, the description “Trip expenses & transport finance”, and the tagline “Har safar ka financial saathi.” in the landing-page brand header, on sign-in and all role dashboards. The slogan stays beside the brand rather than under the landing-page action buttons. The OurAdmin and Lender banners retain their operational descriptions separately. The original project folder and database path are unchanged for seamless upgrades. Active owner, driver, OurAdmin and lender credentials are retained.

The wide-screen public page introduces RaahiFin in a two-column layout, with the illustrative dashboard and driver wallet on the left and the product introduction over a taller, wider photograph on the right. Both columns share a top edge and stretch to an aligned height; the image retains its aspect ratio and uses a graduated text-protection overlay. Compact preview panels keep the workspace and wallet side-by-side at ordinary laptop widths; at tablet and phone widths the introduction appears first and the preview follows. All three connected product capabilities (without numbered development-phase labels), both funding journeys and the four role cards use the available page width; the layout stacks naturally on narrower screens. **Login** and **Create account** are top-right navigation actions (shown together below the brand on narrow phones). The authentication form opens only after choosing one; Back to home and logout return to the landing page. The product page uses only static illustrative data and never reads business or account records. The footer retains the brand and navigation only; the existing in-page explanation of simulated payment and lending workflows remains. All 100 seeded organizations now have distinct, fictional Indian business names, named transport owners and legacy contact fields. Merchant names, freight customers and masked bank labels have been refreshed; UPI handles end in the reserved, non-payable `@raahifin.invalid` domain. The sign-in card retains its compact test credential reference. Fleet Financial Intelligence has an All / Fleet details / Driver details filter inside **Financial Analytics** only. Fraud & anomalies, Predictive budgeting and Merchant intelligence use the signed-in transport business's full history and their own controls. The earlier technical historical regression display has been replaced with a plain-language past-trip comparison.

Stop Streamlit (Ctrl+C), back up your existing `data/fleetpay.db` if present, and copy the new project source files (especially `app.py`, `landing.py`, `seed_identity.py`, `auth.py`, `data.py`, `intelligence.py`, `proofs.py`, `lending.py`, `lending_portal.py`, `ui.css`, `.streamlit/config.toml` and the complete `static/` folder (including fonts and backgrounds)). Restart Streamlit. On first sign-in after this upgrade, a one-time migration updates recognized old generated names and labels. It preserves existing business IDs, assigned vehicles/drivers, recorded amounts, original registration numbers, user-uploaded documents, account credentials and financial records. Former Finance Administrator account rows and historical audit entries are retained, but all earlier finance administrator credentials (both seeded and custom) are disabled; they are not promoted to Owner. Use the corresponding Transport Owner login instead. Previously attached documents/QRs may still show the historical names or handles; they are deliberately not rewritten. Custom signup names are preserved apart from the former automatically appended “ (Demo)” suffix. The local accounts table is created automatically. Legacy single-fleet databases are still migrated to FO-001 plus the other 99 synthetic organizations. Keep the original folder/database names for compatibility.

## Login and create account

Open the app, then choose **Login** in the upper-right corner. The compact login page displays a short **test-only credential reference** for the first sample organization; the separate Try a demo account panel and selectors have been removed. These are the default credentials:

| Role | Username | Password |
|---|---|---|
| Transport Owner | owner.fo-001 | Demo@123 |
| Driver (first driver) | driver.d001 | Demo@123 |
| RaahiFin OurAdmin | admin.raahifin | Demo@123 |
| Lender – Setu Meridian Capital | lender.setu | Demo@123 |
| Lender – Kavach Route Finance | lender.kavach | Demo@123 |

To switch organization/role, log out, choose Login from the landing page and enter the desired username manually. For any sample business FO-001 to FO-100, use owner.fo-001 (replace the organization number). Drivers of FO-001 use driver.d001 through driver.d120; other organizations use their driver ID, e.g. driver.o002-d001. The shared sample password is Demo@123. The Team accounts screen and trip records show specific driver IDs. No identity switching is possible inside the logged-in workspace. For new users, choose **Create account** to create a Transport Owner account and a separate 20-vehicle synthetic starter business. The Transport Owner can add accounts for existing drivers through **Team accounts** in Phase 1. New account passwords are salted PBKDF2 hashes in local SQLite, never displayed. The public test credentials only apply to seeded businesses and the fictional partner/admin accounts: this remains a local demo, not production identity verification or access control.

## Start in VS Code (Windows)

1. Extract the project ZIP. Open its **FleetPayAI** folder in VS Code (File → Open Folder).
2. Open Terminal → New Terminal and run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

If `py` is unavailable use `python` for the first line. Alternatively double-click `launch_windows.bat` from Explorer; it creates a local virtual environment, installs requirements, and starts the app. Open the local URL printed by Streamlit (normally http://localhost:8501). Stop with Ctrl+C.

For macOS/Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

Python 3.11 or 3.12 recommended. The project uses the dependency versions specified in requirements.txt. The updated backend and visual source/theme checks are covered by automated tests; verify the actual Streamlit layout and font rendering on your local installation. Internet access is needed once for package installation. No API key or paid AI service is required.

## Transport Owner: three product tabs

| Phase | Workspaces |
|---|---|
| 1 · Fleet Expense Management | Overview; Trips & budgets; Approvals (emergency funding + self-funded claims); Ledger & reconciliation; Team accounts (driver credentials) |
| 2 · Fleet Financial Intelligence | Financial analytics; Fraud & anomalies; Predictive budgeting; Merchant intelligence |
| 3 · Fleet Embedded Finance | Fleet credit profile; Finance products; Enquiry pipeline |

## OurAdmin and lender portal (simulated financing marketplace)

The new finance workflow extends the existing enquiries and preserves existing transport and expense records. On startup it creates additional local SQLite tables and attaches legacy enquiries to the queue; existing enquiries are never automatically shared.

### Journey and permissions

| Stage | Responsible role | Visibility and action |
|---|---|---|
| Enquiry recorded | Transport Owner | Internal company and OurAdmin queue; not shared with lenders |
| Awaiting routing | Transport Owner | Owner confirms sharing of requested product and limited business/operating snapshot |
| Routed | OurAdmin | Match product and ticket size with one active partner, record a routing reason |
| Review | Assigned lender | Review shared business profile; start review, request documents, give feedback, review checkpoints |
| Documents requested / submitted | Transport Owner | Upload fictional/redacted supporting files directly to currently assigned lender |
| Offer issued | Assigned lender | Complete checklist and document reviews; issue indicative amount, interest/discount, tenure, fee and conditions |
| Offer accepted / declined | Transport Owner | Review and record a simulated acceptance or decline |
| Disbursed / Closed | Assigned lender | Record simulated disbursement, dues schedule and collections; close fully paid facility |
| Declined / Withdrawn | Owner / OurAdmin / lender as appropriate | OurAdmin may reroute a declined enquiry to another eligible partner; withdrawal revokes future lender access |

### OurAdmin workspace
- **Enquiry Routing:** cross-business queue, product/stage filtering, eligible active lender matching and audit trail. Manual routing of consented enquiries; a previous lender loses access after rerouting.
- **Lender Onboarding:** register institution, contact, city, products, ticket limits and portal username/password; set Pending review, Active or Paused. Paused partners receive no new routing but may service assigned enquiries. New lenders cannot self-register through the public business signup.
- **Portfolio Monitor:** oversee simulated facilities and their repayment records.
- **Commercial Model:** internal subscription/profitability model, relocated from the transport workspace.

### Lender workspace
- **Overview:** institution-specific pipeline and stage counts.
- **Enquiry Inbox:** assigned cases only, restricted company and operating profile, document/changelog review, manual approval checklist, indicative offer builder, decline reason, accepted-offer disbursement.
- **Financed Portfolio:** facility balance, repayment/installment schedule, partial or full collections and closure.
- **Partner Profile:** institution identity, supported products, ticket limits and onboarding status.

### Test an end-to-end journey
1. Log in as `owner.fo-001` and open **Fleet Embedded Finance → Finance products → Working capital**. Submit the default INR 5 lakh, 12-month enquiry.
2. Open **Enquiry pipeline**, select your enquiry, check the sharing consent and choose **Authorize & send to OurAdmin**.
3. Log out. Sign in as `admin.raahifin`. Open **Enquiry Routing**, select that enquiry, choose Setu Meridian Capital and route.
4. Log in as `lender.setu`. In **Enquiry Inbox**, select the assigned case, start review, request a document and enter instructions.
5. Sign in as `owner.fo-001`. Open **Enquiry pipeline**, upload a small fictional TXT file in response to the document request.
6. Return to the lender account. Download the file, mark reviewed or request resubmission. Save all simulated review checkpoints, enter indicative terms and issue offer.
7. Return to the Transport Owner, accept the simulated offer. Return to lender, record disbursement, then partial/full simulated repayment.
8. Check that the second lender `lender.kavach` does not see the enquiry; check owner pipeline and admin portfolio. All published test users use password `Demo@123`.

The POC models working capital using reducing-balance EMI, bill discounting as an upfront discount with a single maturity repayment (no reserve settlement), and fuel credit as a single assumed draw with interest and a maturity repayment. Loans and repayment records are separate from trip wallets. The platform never executes payment, real lending, actual KYC/AML, bank/bureau verification, authentic document checking, legal offers, actual credit decisions, account-agreement execution or collections. Use fictional/redacted documents only; the sample credentials and local SQLite file are **not suitable for production deployment**. Real rollout requires partner agreements, appropriate compliance review, production authentication, consent and privacy controls, encryption, secure document storage, credit underwriting, integration reconciliation and access auditing.

## Driver-specific workspace
Drivers see three different tabs, not the owner's financial intelligence or embedded-finance dashboards:

| Tab | Driver functionality |
|---|---|
| My Trip & Wallet | Assigned route, vehicle, trip balance, advance, emergency funds, booked expenses and recent activity |
| Expenses & Emergency Funding | Record routine, unbilled or self-funded expenses; upload proof or OCR/QR evidence; submit emergency funding requests |
| My Requests & Payments | Track request decisions, approved amounts and simulated payment references; track reimbursements and view or export own expense and trip history |

The signed-in driver's assigned trip IDs scope the visible trip, request, expense and payment records. Drivers with no active trip can still see their histories. Internal risk scoring runs and is available in the transport owner's review centre. The local credential flow is for testing, not production authorization; balances reflect the simulated ledger, not a bank wallet.

### Suggested five-minute demo

1. Start as **Transport Owner**. Check active trips, allocation, spend, residual balance and approval queue.
2. Log out and sign in with a **Driver** account with an active trip from the demo credentials on the login screen. Open **Expenses & Emergency Funding** and select **Request emergency funding**, choose merchant/category, set amount and reason. Use the generated sample invoice and QR (or upload your own safe test images). The sample is synthetic, not an OCR result. Review the submitted document and request details, then submit. Internal risk findings are shown in the owner approval centre.
3. Log out and sign back in as Transport Owner. Choose **Approvals** and the new request by ID. Review supporting images, fields and risk checks. Choose partial or full approval, a simulated payment mode, and a review note. Hold or reject if appropriate. High-risk approval requires a note; duplicate evidence is blocked.
4. Choose **Approve & simulate**. Merchant UPI posts an expense and emergency funding of equal amount. Card top-up and driver transfer increase the pooled trip balance; log later spending in the driver workspace. No actual money moves. Review payment ledger, audit trail and trip balance. Log out and sign back in as the same driver and check **My Requests & Payments** to track the approval and payment.
5. In Phase 2, review risk distribution and outliers, cost/km, merchant concentration, and a configurable trip-budget forecast. The budget planner shows the estimated allocation and whether it would have covered similar recorded completed trips. Select all vehicles or drivers, or a specific vehicle/driver, using the filter inside Financial Analytics.
6. In Phase 3, compare credit profile components and calculate working capital EMI, bill discounting proceeds, and fuel credit interest. Submit a mock enquiry and view its pipeline. Sign in as OurAdmin to explore the internal commercial model.

## Plain-language intelligence

- **Financial Analytics scope filter:** All shows the transport business's full history; Fleet details allows All vehicles or one registration; Driver details allows All drivers or one driver ID. The filter appears only under Financial Analytics and scopes its charts, tables and exports. Financial Analytics also offers a trip-start reporting period and a vehicle/driver spending summary. Fraud & anomalies (including outlier comparisons), Predictive budgeting and Merchant intelligence use the full owner-scoped business history independently, with their own controls. Phase 1 and Phase 3 are unaffected.
- **Past trip cost guide:** uses completed trips with spend and distance within ±20% of the planned distance, prioritizing the selected origin/destination direction if at least three match. If not, similar-distance trips on other routes may be used. Displays typical spend (median), middle-half cost range, the number of examples and how many past trips the proposed budget would have covered. Fewer than three comparable trips show individual examples without a typical range; no matches show an explicit notice. This descriptive comparison is not a predictive accuracy score or guarantee. The scenario estimate still derives from user-entered fuel, toll, allowance, maintenance and reserve assumptions.

- **Merchant intelligence:** identify top merchants by recorded spend and prioritize merchants that need checking by their recorded spend. 'Known in directory' and 'Details to check' are pre-assigned synthetic directory flags, not actual merchant verification. A review is triggered by a directory warning or at least one request scoring 60 or above (all statuses). The review ranking uses recorded expenses and request warnings. Spend at merchants flagged for review is not a confirmed loss. Select a merchant to inspect transactions and requests.
- **Repeated driver & merchant requests:** group by exact driver/merchant IDs, exclude NA and show pairs with at least two emergency requests. Share is the pair's count divided by all named-merchant emergency requests for that driver. It is a review signal, not evidence of collusion, and includes all request statuses. The separate regular-merchant-use table shows booked spend at the same merchant on at least two different trips, including spend share; it remains useful when no emergency pair repeats.
- **Minimum risk score to show:** user-selected filter, default 60. Lowering it reveals more requests without changing their scores. New claims receive rule points, summed and capped at 100; historical demo scores are synthetic. The panel lists exact warning-point rules and selected-request findings.
- **Expenses that cost more than usual:** compare recorded expense against the 95th percentile of same-category completed-trip expense history (at least 20 records), then show actual amount, high-end reference, rupees above reference, and suggested check. The historical reference may include the expense being reviewed if it is a completed trip; this is a descriptive benchmark, not a production fraud detector or market rate. Review the bill, route, quantity and reason. Actual paid vs reference is not confirmed savings.

### Indicative fleet credit-readiness score

The score is a transparent, deterministic operational indicator out of 100; it is not a bureau rating, probability of default, validated lending score or loan eligibility guarantee.

| Component | Maximum points | Basis |
|---|---:|---|
| Budget adherence | 35 | Share of completed trips within budget + emergency funding |
| Low high-risk claim share | 30 | One minus the share of emergency requests carrying risk score ≥60 |
| Trip history depth | 20 | Completed trips, capped at 150 for full points |
| Active operations | 15 | Share of trips marked active, capped at 30% for full points |

Snapshot at owner consent contains only the business and owner's display name, city, aggregate vehicle/trip counts, recorded spend, unpaid invoices, high-risk request counts and score components. It does not expose driver-level expense evidence or banking credentials. Lenders request additional fictional supporting documents through their assigned case.

## Owner approvals and financial ledger drill-down

The separate Reimbursements tab has been removed. Approval queues now show all four status totals (All, Open, Approved, Rejected), with the selected queue highlighted. The count, requested/claimed amount, high-risk count (emergency), and settled/reimbursed amount update from exactly that queue; Open includes Pending and Held, and settled payments are linked by request ID. Empty queues show zero metrics instead of a misleading open-only summary. **Approvals** now includes a selector for **Emergency funding** and **Self-funded claims**. All existing reimbursement evidence and approve / hold / reject functions remain available. The selected emergency request uses a high-contrast text-based risk score out of 100, named risk band, thresholds, review guidance and individual findings. It is not a fraud probability.

**Ledger & reconciliation** has shared vehicle, driver, route, trip status and trip ID filters. A shared transaction/event date filter applies to payments, expenses and audit events, but not to lifetime trip settlement. Search, amounts, categories, funding source, merchant, payment method, reimbursement status and activity-specific filters support narrower worklists. Export buttons use filtered rows.

| Workspace | What it measures | What you can inspect |
|---|---|---|
| Payment ledger | Recorded emergency releases and approved reimbursements, counted once. Original trip allocations are budgets, not payment events. | Direct merchant payments, wallet top-ups, reimbursements, reference, related request/expense, reason, review note, linked expenses where exact references exist. Charts show purpose and top vehicles receiving funds. |
| Expense ledger | Booked trip expenses, split between company-funded and self-funded spending. | Cost by category and vehicle, outstanding/approved reimbursements, invoice, merchant, funding source and documents. |
| Trip reconciliation | Lifetime trip allocation + settled emergency funding − company-funded expenses = residual balance. | Route, driver, vehicle, status, full-lifetime payment/expense/claim histories, total cost, self-funded costs, open items and closure readiness. Completed trips are read-only. Pending/held emergency requests or reimbursement claims block closing. A residual balance is disclosed; no real refund/sweep occurs. |
| Audit trail | Recorded operational activity (who, what, when), not transaction amounts added together. | Event type, actor, descriptive related record, exact reference and trip, action, note and filtered history. Workspace setup events have no linked transaction. Related record IDs and original event notes remain available in technical details and CSV. Seeded historical transactions do not have a complete replayed audit; new decisions record the owner login, legacy actor labels are retained. Lending cases have separate case activity logs. |

### Reading an activity record

The activity row records the action at the time it happened. For example, a held emergency request may later be approved. The related record section shows the **current** category, requested/recorded amount, current status when relevant, vehicle, driver, route and exact reference; it does not rewrite the historical decision. The lookup uses the recorded event type and exact reference against the signed-in business's data. Workspace initialization is a setup event without a linked transaction; missing or mismatched references are explicitly marked unavailable, rather than displaying a method object or silently assigning a different record. The original audit ID, original related item, actor, action and note remain available under **Original audit reference & technical details** and in the filtered CSV. Finance enquiries and account setup are business-level records rather than trip records. No underlying audit records or database schemas are changed.

Example: a ₹10,000 initial trip budget plus ₹3,000 settled wallet top-up and ₹8,000 company-funded expenses leaves ₹5,000 in the trip allocation. If the driver personally pays ₹1,000, total booked trip cost is ₹9,000, but wallet balance stays ₹5,000. Reimbursing ₹1,000 records a separate payment, and does not increase expense cost to ₹10,000. All figures are simulated.

## Evidence processing

- The generated sample route works without OCR, and is clearly marked as synthetic.
- Upload PNG/JPEG/WEBP receipt images. **Optional real OCR** uses the locally installed Tesseract command-line executable, if found on PATH. Install Tesseract separately for your OS if desired. Restart the VS Code terminal after updating PATH; run `tesseract --version` to verify. No Python OCR package is required. When absent or OCR fails it explicitly requests manual review.
- OpenCV decodes a UPI URI from an uploaded QR image. A generated QR uses a fictional `@raahifin.invalid` address; never pay it. The UI compares the parsed or manually entered address against the demo directory. This is not a real bank/PSP beneficiary validation or transaction lookup.
- Validation checks include exact file hash/invoice duplicates, OCR amount, vehicle consistency, merchant directory, QR consistency, historical expense benchmark and repeat requests. Scores are capped at 100 and findings are explainable. Thresholds: <25 low, 25–59 review, ≥60 high. No authenticity guarantee or image-forensics model.
- Upload Documents accepts up to five JPG/PNG/WEBP images, MP4/MOV/WEBM videos, PDF or TXT files (25 MB per file, 50 MB total). Images, compatible videos and text can be previewed; originals can be downloaded. Other proof is manually reviewed, not automatically authenticated. File signatures and SHA-256 help identify format and exact repeated expense proof; they do not prove legitimacy or scan for malware.
- Evidence images, supporting documents and extracted fields are stored in local SQLite. Use synthetic/redacted receipts only. This is not an encrypted document vault.

## Data and persistence

The first entry into Login or Create account creates `data/fleetpay.db` automatically; merely viewing the landing page does not initialize the database. The deterministic fresh demo includes 100 owner organizations, 8,838 vehicles (20–150 per owner), 10,565 drivers, 24,023 trips, 200,625 expenses, 8,938 emergency requests, and 600 freight receivables. Owners FO-002 through FO-100 each have a synthetic pending self-funded claim with a sample text document. FO-001 retains the original 100-vehicle demo. Existing databases may have slightly different totals after migration or manual edits. All generated business, owner, employee and merchant names are fictional illustrative identities; resemblance to real entities is coincidental, and no actual driver, company or fleet data is used.

Enter one of the test credentials shown on the login page or use your created account. Trip and vehicle assignments, merchant directory, expenses, requests, proof, approvals, reimbursements, analytics and financing enquiries are scoped to the signed-in organization. New owner accounts add separate demo businesses without modifying the existing 100.

Changes persist across refreshes and application restarts. To reset, stop Streamlit, backup or rename the database and restart; a fresh demo database is created. `FLEETPAY_DB` environment variable can point to a different SQLite file for isolation.

### Database and access model

- Existing business tables: owners, drivers, vehicles, trips, merchants, requests, expenses, payments, reimbursements, supporting records, receivables, applications and audit.
- Local authentication: `accounts` for custom Transport Owner/Driver identities, `portal_accounts` for OurAdmin and Lender identities. Existing legacy finance account rows are preserved but rejected by the identity and authentication layers.
- Lending data: `lender_partners`, `lending_cases`, `lending_events`, `lending_documents`, `lending_offers`, `lending_loans`, `lending_installments`, `lending_repayments`. Existing finance enquiries are attached to the new workflow without automatically sharing them.
- Payments, evidence, repayment and audit history are retained across restarts, with simulated references and status transitions. For production, use properly separated services, database authorization, encrypted evidence storage and tested external payment/lender integration.

### Ledger model

- Trip budget = initial allocation. Funded total = initial allocation + settled emergency payment amounts.
- Balance = initial advance + emergency funding − company-funded expenses. Self Fund does not reduce the wallet. Merchant UPI adds both funding and an expense; a top-up adds funding only until spend is logged.
- Unbilled Expenses uses merchant NA and requires proof plus an expense description. An emergency request with merchant NA requires proof and can only be funded via driver transfer or card top-up.
- Self Fund creates a pending reimbursement claim; the owner may approve, hold or reject with a review note. Approval records a separate simulated reimbursement reference, without adding to the trip wallet or re-booking the expense. Open claims block trip closure.
- All future-facing credit terms are simple illustrative calculations. No real credit approval, payment, fund custody, settlement sweep or external lender submission is performed.
- A request can be held then approved/rejected, or finalized once. SQLite transactions and unique request references prevent duplicate payouts. Residual trip balances are shown, not automatically refunded.

## Project structure

```
FleetPayAI/
  app.py                   Streamlit UI + orchestration + Plotly charts
  landing.py               Public product page and authentication navigation
  branding.py              Shared product descriptor, slogan and title
  seed_identity.py         Fictional Indian business names and masked labels
  ui.css                   Shared enterprise typography and responsive visual system
  static/fonts/            Offline Inter WOFF faces and SIL Open Font License
  static/backgrounds/      Five optimized local photographic hero assets
  data.py                  SQLite schema, seeded data, transactions, audit
  approval_queue.py       Status-scoped approval metrics and request-linked settled payments
  ledger_intelligence.py   Tenant-scoped reporting, payment classification, cost and reconciliation summaries, audit linkage
  auth.py                  Local username/password accounts and tenant binding
  intelligence.py          OCR, QR, rules, budget estimation, credit readiness
  proofs.py                Supporting file validation and metadata
  .streamlit/config.toml    Application theme
  tests/test_workflows.py   Database, funding, risk, OCR and finance tests
  lending.py               Partner/enquiry state machine, access rules and simulated repayment ledger
  lending_portal.py        Streamlit OurAdmin, lender and owner finance workspaces
  tests/test_lending.py    Partner onboarding, consent, routing, scoped access, offer and repayment tests
  tests/test_ui.py          Streamlit login, role and approval workflow
  tests/test_visual_theme.py Offline theme, type scale, contrast, font and source checks
  tests/test_backgrounds.py Role mappings, local photo assets and theme scoping
  tests/test_ledger_intelligence.py Financial summaries, filters, closure readiness and audit linkage
  tests/test_intelligence_tab_scope.py Financial Analytics-only filter isolation
  tests/test_approval_queue.py Approval status counts, amounts and UI queue binding
  tests/test_auth_intelligence.py Account and analytics tests
  requirements.txt
  launch_windows.bat
```

## Tests

```bash
python -m unittest discover -s tests -v
```

Workflow tests use temporary databases; they do not alter the running demo DB. The four-role validation covers disabled legacy logins without destructive migration, owner-only finance actions, driver restrictions, lender isolation, partner onboarding, offer and repayment lifecycle, and existing expense workflows. The Streamlit AppTest suite additionally checks landing and login screens, role navigation, and account flows when Streamlit is installed. OCR test runs if Tesseract is installed; QR test runs if OpenCV installed.

## Scope and limitations

- Public demo credentials intentionally allow access to the original 100 fake businesses; use only synthetic/redacted information. Custom accounts use salted password hashes and a locally bound organization/role, but production use requires secure identity, session management, rate limiting, authorization checks across the entire service, recovery, and maker-checker. Only the Transport Owner can simulate expense or reimbursement approvals; lending offers and funding entries belong to the assigned lender.
- No real bank/UPI/card/lender integrations, no automated funds release, no true identity, GST or beneficiary checks. No payment screenshots treated as settlement proof.
- The risk score combines deterministic rules; historical risks and merchant profiles are synthetic. A high score is an investigation signal, not proof of fraud. Comparable-trip history and the scenario estimate are planning support based on synthetic data, not a validated prediction.
- No live GPS/telematics, trip routing optimization, production ML training, or credit bureau integration. Cost optimization compares routes/classes and uses a hypothetical benchmark.
- The commercial model and finance rates are editable assumptions. Fees, taxes, underwriting and contractual details are excluded.
- Before production, add proper RBAC, secure evidence storage, monitoring, consent, reconciliation callbacks, fraud controls, real payment-partner integration, lender governance and jurisdiction-specific compliance review.
