import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import AdminLoginPage from "@/app/(auth)/login/page";
import AccountSecurityPage from "@/app/(dashboard)/security/page";

const mockLogin = vi.fn();
const mockMe = vi.fn();
const mockSetup = vi.fn();
const mockConfirm = vi.fn();
const mockPush = vi.fn();

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mockPush }) }));
vi.mock("@/lib/auth", () => ({ setAccessToken: vi.fn() }));
vi.mock("@/components/AdminShell", () => ({
  AdminPageHeader: ({ title }: { title: string }) => <h1>{title}</h1>,
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: {
    login: (...a: unknown[]) => mockLogin(...a),
    me: () => mockMe(),
    mfaSetup: () => mockSetup(),
    mfaConfirm: (...a: unknown[]) => mockConfirm(...a),
    mfaDisable: vi.fn(),
  },
}));

const apiError = (status: number, detail: string) =>
  new Error(`API /admin/auth/login failed (${status}): ${JSON.stringify({ detail })}`);

describe("operator MFA (R07)", () => {
  beforeEach(() => {
    [mockLogin, mockMe, mockSetup, mockConfirm, mockPush].forEach((m) => m.mockReset());
  });
  afterEach(() => cleanup());

  it("asks for an authenticator code when the server requires one, then signs in", async () => {
    mockLogin
      .mockRejectedValueOnce(apiError(401, "mfa_required"))
      .mockResolvedValueOnce({ access_token: "t", admin: { email: "op@example.com" } });
    render(<AdminLoginPage />);
    fireEvent.change(screen.getByPlaceholderText("superadmin@verisprint.dev"), { target: { value: "op@example.com" } });
    fireEvent.change(screen.getByPlaceholderText("••••••••••••••••"), { target: { value: "pw" } });
    fireEvent.click(screen.getByRole("button", { name: /Authenticate Operator/ }));

    const codeField = await screen.findByLabelText("Authenticator Code");
    expect(mockPush).not.toHaveBeenCalled();
    fireEvent.change(codeField, { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: /Authenticate Operator/ }));
    await waitFor(() => expect(mockLogin).toHaveBeenLastCalledWith("op@example.com", "pw", "123456"));
    await waitFor(() => expect(mockPush).toHaveBeenCalledWith("/"));
  });

  it("explains enrollment when the environment requires MFA", async () => {
    mockLogin.mockRejectedValueOnce(apiError(403, "mfa_enrollment_required"));
    render(<AdminLoginPage />);
    fireEvent.change(screen.getByPlaceholderText("superadmin@verisprint.dev"), { target: { value: "op@example.com" } });
    fireEvent.change(screen.getByPlaceholderText("••••••••••••••••"), { target: { value: "pw" } });
    fireEvent.click(screen.getByRole("button", { name: /Authenticate Operator/ }));
    expect(await screen.findByText(/enroll-mfa/)).toBeInTheDocument();
  });

  it("enrolls an authenticator and shows recovery codes once", async () => {
    mockMe
      .mockResolvedValueOnce({ id: "1", email: "op@example.com", mfa_enabled: false })
      .mockResolvedValueOnce({ id: "1", email: "op@example.com", mfa_enabled: true });
    mockSetup.mockResolvedValue({ secret: "JBSWY3DPEHPK3PXP", otpauth_uri: "otpauth://totp/x?secret=JBSWY3DPEHPK3PXP" });
    mockConfirm.mockResolvedValue({ recovery_codes: ["aaaa1111-bbbb2222", "cccc3333-dddd4444"] });

    render(<AccountSecurityPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Set up authenticator app" }));
    expect(await screen.findByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Authenticator code"), { target: { value: "654321" } });
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));

    await waitFor(() => expect(mockConfirm).toHaveBeenCalledWith("654321"));
    expect(await screen.findByText("aaaa1111-bbbb2222")).toBeInTheDocument();
    expect(await screen.findByText("On")).toBeInTheDocument();
  });
});
