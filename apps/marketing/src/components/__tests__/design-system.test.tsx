import { describe, expect, it } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import {
  AssuranceRiskPreview,
  Button,
  ClaimComparisonPreview,
  DsAccordion,
  DsTabs,
  IntegrationLogoGrid,
  KpiCard,
  ProductAvailabilityMatrix,
  ProgressBar,
  VerificationWorkflow,
} from "@/components/ds";

describe("VeriSprint Design System & Custom Assurance Previews", () => {
  it("renders CVA Button variants and disables when loading", () => {
    render(
      <div>
        <Button variant="primary">Run Audit</Button>
        <Button variant="cta" loading>
          Publishing
        </Button>
      </div>,
    );
    expect(screen.getByRole("button", { name: "Run Audit" })).not.toBeDisabled();
    expect(screen.getByRole("button", { name: "Publishing" })).toBeDisabled();
  });

  it("renders KpiCard tabular metrics and ProgressBar", () => {
    render(
      <div>
        <KpiCard label="Verified Coverage" value="93%" delta="+12.4% vs last sprint" deltaTone="success" />
        <ProgressBar value={75} label="Milestone Completion" />
      </div>,
    );
    expect(screen.getByText("93%")).toBeInTheDocument();
    expect(screen.getByText("75%")).toBeInTheDocument();
  });

  it("switches Radix Tabs and expands Radix Accordion items", () => {
    render(
      <div>
        <DsTabs
          defaultValue="static"
          items={[
            { value: "static", label: "Static Scan", content: <p>Static diff evidence</p> },
            { value: "runtime", label: "Runtime Probe", content: <p>Staging HTTP probe</p> },
          ]}
        />
        <DsAccordion
          items={[
            { value: "q1", trigger: "Does VeriSprint auto-authorize payment?", content: "Never — human sign-off is required." },
          ]}
        />
      </div>,
    );
    expect(screen.getByText("Static diff evidence")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Does VeriSprint auto-authorize payment?" }));
    expect(screen.getByText("Never — human sign-off is required.")).toBeInTheDocument();
  });

  it("renders custom VeriSprint interactive previews with honest disclosures", () => {
    render(
      <div>
        <VerificationWorkflow />
        <AssuranceRiskPreview />
        <ClaimComparisonPreview />
        <IntegrationLogoGrid />
        <ProductAvailabilityMatrix />
      </div>,
    );
    expect(screen.getByText("From Claim to Auditable Readiness Verdict")).toBeInTheDocument();
    expect(screen.getByText("Unauthenticated JSON leak on /api/admin")).toBeInTheDocument();
    expect(screen.getByText(/never auto-authorizes payment/i)).toBeInTheDocument();
    expect(screen.getByText("GitHub")).toBeInTheDocument();
    expect(screen.getByText("Platform Availability")).toBeInTheDocument();
  });
});
