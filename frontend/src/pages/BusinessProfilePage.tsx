import { useState } from "react";
import { Building2, LoaderCircle, LogOut } from "lucide-react";

import type { Business } from "../lib/api";
import PageHeading from "../components/PageHeading";

interface BusinessProfilePageProps {
  business: Business;
  email: string;
  onLogout: () => Promise<void>;
}

export default function BusinessProfilePage({ business, email, onLogout }: BusinessProfilePageProps) {
  const [busy, setBusy] = useState(false);
  async function logout() {
    setBusy(true);
    await onLogout();
  }

  return (
    <div className="page-stack">
      <PageHeading
        eyebrow="ACCOUNT / BUSINESS"
        title="Business profile"
        description="Business information saved with your account."
      />

      <section className="surface form-surface">
        <div className="section-title-row">
          <div className="section-icon"><Building2 size={18} /></div>
          <div><h2>{business.business_name}</h2><p>Business information</p></div>
        </div>
        <dl className="profile-detail-grid">
          <div><dt>Owner</dt><dd>{business.owner_name}</dd></div>
          <div><dt>Contact</dt><dd>{business.contact}</dd></div>
          <div><dt>Category</dt><dd>{business.business_type}</dd></div>
          <div><dt>Location</dt><dd>{business.location}</dd></div>
          <div><dt>Years operating</dt><dd>{business.years_of_operation}</dd></div>
          <div><dt>Registration</dt><dd>{business.registration_status === "registered" ? business.registration_number || "Registered" : "Unregistered"}</dd></div>
          <div className="profile-detail-wide"><dt>Products or services</dt><dd>{business.main_products_services || "Not provided"}</dd></div>
        </dl>
      </section>

      <section className="surface profile-account-row">
        <div><span className="eyebrow">ACCOUNT</span><strong>{email}</strong></div>
        <button className="button button-secondary" disabled={busy} type="button" onClick={logout}>
          {busy ? <LoaderCircle size={16} className="spin" /> : <LogOut size={16} />}
          Log out
        </button>
      </section>
    </div>
  );
}