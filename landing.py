"""Public product page, with an illustrative, read-only workspace preview."""
import streamlit as st

BRAND = """
<div class="rf-public-brand">
  <div class="auth-mark" aria-hidden="true">RF</div>
  <div><strong>Raahi<span>Fin</span></strong><small>Transport finance</small></div>
</div>
""".strip()

NAV = """
<nav class="rf-public-links" aria-label="Product navigation">
  <a href="#rf-platform" target="_self">Platform</a>
  <a href="#rf-flow" target="_self">How it works</a>
  <a href="#rf-roles" target="_self">Who it's for</a>
</nav>
""".strip()

LANDING = """
<div class="rf-public-content" id="rf-top">
<div class="rf-hero-layout">
<section class="rf-public-hero" aria-labelledby="rf-intro">
  <p class="rf-public-kicker">Trip expenses &amp; transport finance</p>
  <h1 id="rf-intro">Financial clarity for every trip.<br><span>Confidence for every mile.</span></h1>
  <p class="rf-hero-description">Give drivers access to <strong>emergency funds</strong>, keep transport expenses transparent, and turn your fleet's operating history into smarter financial decisions.</p>
  <div class="rf-hero-actions">
    <a class="rf-primary-link" href="#rf-platform" target="_self">Explore the platform <span aria-hidden="true">↓</span></a>
    <a class="rf-secondary-link" href="#rf-flow" target="_self">See how it works <span aria-hidden="true">→</span></a>
  </div>
  <p class="rf-public-slogan">Har safar ka financial saathi.</p>
</section>
<section class="rf-showcase" aria-label="Illustrative RaahiFin workspace preview">
  <div class="rf-window">
    <div class="rf-window-top">
      <div class="rf-window-brand"><span class="rf-window-mark">RF</span><b>RaahiFin</b><span class="rf-window-separator"></span><span class="rf-window-path">Fleet Expense Management</span></div>
      <span class="rf-window-context">Illustrative workspace</span>
    </div>
    <div class="rf-window-body">
      <div class="rf-window-main">
        <div class="rf-workspace-heading"><div><h2>Kaveri Meridian Roadlines</h2><p>Vikram Rao · Transport Owner</p></div><span class="rf-period">Current trips</span></div>
        <div class="rf-preview-metrics">
          <div><small>Active vehicles</small><strong>80</strong><span>of 100 vehicles</span></div>
          <div><small>Trip funds</small><strong>₹18.40 L</strong><span>Initial + emergency</span></div>
          <div><small>Available balance</small><strong>₹4.25 L</strong><span>Across active trips</span></div>
        </div>
        <div class="rf-preview-grid">
          <div class="rf-preview-panel">
            <h3>Expense mix</h3><p class="rf-spend-total">₹14.15 L <small>recorded</small></p>
            <div class="rf-spend-stack" role="img" aria-label="Fuel 55 percent, toll 18 percent, repairs 12 percent, other 15 percent"><i></i><i></i><i></i><i></i></div>
            <div class="rf-spend-legend"><span><i class="rf-legend-fuel"></i>Fuel <b>55%</b></span><span><i class="rf-legend-toll"></i>Toll <b>18%</b></span><span><i class="rf-legend-repair"></i>Repair <b>12%</b></span><span><i class="rf-legend-other"></i>Other <b>15%</b></span></div>
          </div>
          <div class="rf-preview-panel rf-recent-panel">
            <h3>Recent expense requests</h3>
            <div class="rf-request-row"><div><b>Ramesh Kumar</b><small>Vehicle repair</small></div><strong>₹4,500</strong><span class="rf-status-ok">Approved</span></div>
            <div class="rf-request-row"><div><b>Manoj Singh</b><small>Tyre replacement</small></div><strong>₹8,200</strong><span class="rf-status-review">In review</span></div>
            <div class="rf-request-row"><div><b>Prakash Reddy</b><small>Additional fuel</small></div><strong>₹3,000</strong><span class="rf-status-review">Pending</span></div>
          </div>
        </div>
      </div>
      <aside class="rf-funding-preview" aria-label="Illustrative emergency funding journey">
        <div class="rf-funding-heading"><span>Driver wallet</span><span class="rf-window-mark">RF</span></div>
        <p class="rf-funding-title">Emergency repair request</p>
        <p class="rf-funding-route">Bengaluru <span>→</span> Mumbai</p>
        <div class="rf-funding-amount"><span>Approved funding</span><strong>₹4,500</strong><small>Card top-up · Simulated</small></div>
        <ol class="rf-funding-timeline"><li>Repair bill uploaded</li><li>Owner approved the expense</li><li>Funds recorded in trip balance</li></ol>
        <div class="rf-funding-balance"><span>Available after top-up</span><strong>₹5,700</strong><small>Previously ₹1,200 · before repair spend</small></div>
      </aside>
    </div>
  </div>
  <div class="rf-showcase-note">Illustrative dashboard and wallet flow. No real payments or live business records.</div>
</section>
</div>
<section class="rf-public-section rf-platform-section" id="rf-platform" aria-labelledby="rf-phases">
  <div class="rf-public-heading"><h2 id="rf-phases">Finance that grows with your fleet.</h2><p>Three connected product phases, built around a single trip-to-finance workflow.</p></div>
  <div class="rf-phase-grid">
    <article class="rf-phase rf-phase-expense">
      <div class="rf-phase-visual rf-visual-wallet"><div><span>Trip balance</span><strong>₹12,500</strong></div><div class="rf-phase-wallet-bar"><i></i></div><small>Advance · Spending · Available</small></div>
      <span class="rf-phase-label">Phase 1</span><h3>Fleet Expense Management</h3>
      <p>Digitise trip budgets, record routine and unbilled expenses, review supporting proof and approve emergency funding or self-funded claims.</p>
      <ul><li>Trip wallet &amp; expense tracking</li><li>OCR, QR and proof-based approvals</li><li>Payment history &amp; reconciliation</li></ul>
    </article>
    <article class="rf-phase rf-phase-intelligence">
      <div class="rf-phase-visual rf-visual-spend"><div><span>Spend patterns</span><strong>Cost per km</strong></div><div class="rf-mini-chart" aria-label="Illustrative cost comparison"><i style="--height:44%"></i><i style="--height:67%"></i><i style="--height:50%"></i><i style="--height:83%"></i><i style="--height:59%"></i><i style="--height:100%"></i><i style="--height:70%"></i></div><small>Compare routes, drivers and vehicles</small></div>
      <span class="rf-phase-label">Phase 2</span><h3>Fleet Financial Intelligence</h3>
      <p>Find unusual spending, understand merchant relationships and estimate the cost of the next trip using comparable trip history.</p>
      <ul><li>Risk signals &amp; expense exceptions</li><li>Fleet, driver &amp; merchant intelligence</li><li>Predictive trip budgeting</li></ul>
    </article>
    <article class="rf-phase rf-phase-finance">
      <div class="rf-phase-visual rf-visual-finance"><div><span>Credit readiness</span><strong>72<span class="rf-score-denom"> / 100</span></strong></div><div class="rf-credit-meter"><i></i></div><small>Indicative operating-data profile</small></div>
      <span class="rf-phase-label">Phase 3</span><h3>Fleet Embedded Finance</h3>
      <p>Use operating history to build an indicative fleet credit profile and submit consented financing enquiries to onboarded financial partners.</p>
      <ul><li>Working capital &amp; fuel credit</li><li>Freight invoice bill discounting</li><li>Partner enquiry, offer &amp; repayment tracking</li></ul>
    </article>
  </div>
</section>
<section class="rf-public-section rf-flow-section" id="rf-flow" aria-labelledby="rf-flow-title">
  <div class="rf-public-heading"><h2 id="rf-flow-title">How RaahiFin works</h2><p>From managing roadside expenses to accessing financing through onboarded partners.</p></div>
  <div class="rf-journey">
    <div class="rf-journey-title"><h3>Trip expenses &amp; emergency funding</h3><span>Driver → Transport Owner</span></div>
    <ol class="rf-flow">
      <li><div class="rf-flow-number">1</div><h3>Request funds</h3><p>The driver enters the amount, reason, bill, photo, video or other payment proof.</p><span>Driver</span></li>
      <li><div class="rf-flow-number">2</div><h3>Check evidence</h3><p>Available OCR, QR extraction and risk rules highlight details that need review.</p><span>RaahiFin</span></li>
      <li><div class="rf-flow-number">3</div><h3>Review &amp; approve</h3><p>The owner approves, partly approves, holds or rejects the request.</p><span>Transport Owner</span></li>
      <li><div class="rf-flow-number">4</div><h3>Allocate funds</h3><p>The owner records a simulated card top-up, driver transfer or merchant UPI payment.</p><span>Transport Owner</span></li>
      <li><div class="rf-flow-number">5</div><h3>Reconcile expenses</h3><p>The owner tracks balances, expenses, reimbursements and trip closure.</p><span>Transport Owner</span></li>
    </ol>
  </div>
  <div class="rf-journey rf-journey-finance">
    <div class="rf-journey-title"><h3>Embedded finance &amp; lending</h3><span>Transport Owner → OurAdmin → Lender</span></div>
    <ol class="rf-flow">
      <li><div class="rf-flow-number">1</div><h3>Submit &amp; consent</h3><p>The owner selects a finance product, enters the amount and authorizes information sharing.</p><span>Transport Owner</span></li>
      <li><div class="rf-flow-number">2</div><h3>Match a lender</h3><p>OurAdmin routes the enquiry to an active partner aligned with the product and amount.</p><span>OurAdmin</span></li>
      <li><div class="rf-flow-number">3</div><h3>Review &amp; offer</h3><p>The lender reviews the profile and supporting records supplied by the owner, then issues indicative terms.</p><span>Lender &amp; Owner</span></li>
      <li><div class="rf-flow-number">4</div><h3>Decide on offer</h3><p>The owner evaluates the proposed amount, rate, tenure and fees, then accepts or declines the offer.</p><span>Transport Owner</span></li>
      <li><div class="rf-flow-number">5</div><h3>Fund &amp; monitor</h3><p>The lender records simulated disbursement, repayment schedule, collections and closure.</p><span>Lender</span></li>
    </ol>
    <p class="rf-journey-note">Only the assigned partner can access the consented enquiry. OurAdmin may reroute a declined enquiry to another eligible partner.</p>
  </div>
</section>
<section class="rf-public-section rf-roles-section" id="rf-roles" aria-labelledby="rf-roles-title">
  <div class="rf-public-heading"><h2 id="rf-roles-title">Four connected workspaces.</h2><p>Each role sees only the tools and records relevant to their responsibilities.</p></div>
  <div class="rf-role-grid">
    <article><div class="rf-role-tag">Manage the business</div><h3>Transport Owner</h3><p>Manage trips, funding approvals, reimbursements, reconciliation, financial intelligence and financing enquiries in one workspace.</p></article>
    <article><div class="rf-role-tag">Manage the trip</div><h3>Driver</h3><p>View assigned trips and balances, record expenses, upload proof, request emergency funding and track reimbursements.</p></article>
    <article><div class="rf-role-tag">Manage the platform</div><h3>OurAdmin</h3><p>Onboard lending partners, route consented enquiries, monitor portfolio performance and oversee the internal commercial model.</p></article>
    <article><div class="rf-role-tag">Manage lending</div><h3>Lender</h3><p>Review assigned enquiries, request documents, issue terms and track simulated funding, repayment and closure.</p></article>
  </div>
  <div class="rf-trust-note"><b>Transparent by design.</b><span>Payment and lending workflows are simulated. Document extraction and risk signals support manual review, not proof of authenticity. Financing enquiries can be routed to onboarded partners through a dedicated lender workspace; all financing terms and decisions are illustrative.</span></div>
</section>
<footer class="rf-public-footer"><div><strong>RaahiFin</strong><span>Har safar ka financial saathi.</span></div><nav aria-label="Footer navigation"><a href="#rf-platform" target="_self">Platform</a><a href="#rf-flow" target="_self">How it works</a><a href="#rf-top" target="_self">Back to top ↑</a></nav><small>Proof of concept · Fictional business data · No regulated payment or lending service.</small></footer>
</div>
""".strip()


def render_landing(open_auth):
    with st.container(key="public_landing"):
        with st.container(key="public_nav"):
            brand, nav, login, signup = st.columns([2.7,4.6,1.1,1.65],vertical_alignment="center")
            with brand:
                st.markdown(BRAND,unsafe_allow_html=True)
            with nav:
                st.markdown(NAV,unsafe_allow_html=True)
            with login:
                st.button("Login",key="landing_login",width="stretch",on_click=open_auth,args=("Login",))
            with signup:
                st.button("Create account",key="landing_signup",type="primary",width="stretch",on_click=open_auth,args=("Create account",))
        st.markdown(LANDING,unsafe_allow_html=True)
