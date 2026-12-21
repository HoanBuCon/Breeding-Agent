import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { Layout } from "@/components/Layout";
import { BannerLayout } from "@/components/SystemBanner";
import { ToastProvider } from "@/components/ui/toast";
import { ApprovalPage } from "@/features/approvals/ApprovalPage";
import { ApprovalsPage } from "@/features/approvals/ApprovalsPage";
import { AuditLogPage } from "@/features/audit/AuditLogPage";
import { ChangePasswordPage } from "@/features/auth/ChangePasswordPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RequireIt, RequireItAdmin, RequireUser } from "@/features/auth/session";
import { ChatPage } from "@/features/chat/ChatPage";
import { DeskQueuePage, DeskTicketPage } from "@/features/desk/DeskPages";
import { PhonePage } from "@/features/phone/PhonePage";
import { MyTicketPage, MyTicketsPage } from "@/features/tickets/TicketsPages";

export function App() {
  const { pathname } = useLocation();
  return (
    <ToastProvider>
      <ErrorBoundary key={pathname}>
        <Routes>
          <Route path="/phone/:token" element={<PhonePage />} />
          <Route element={<Layout />}>
            <Route element={<BannerLayout />}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/chat/:publicId?" element={<ChatPage />} />
              <Route path="/change-password" element={<RequireUser><ChangePasswordPage /></RequireUser>} />
              <Route path="/tickets" element={<RequireUser><MyTicketsPage /></RequireUser>} />
              <Route path="/tickets/:number" element={<RequireUser><MyTicketPage /></RequireUser>} />
              <Route path="/approvals" element={<RequireUser><ApprovalsPage /></RequireUser>} />
              <Route path="/approvals/:number" element={<RequireUser><ApprovalPage /></RequireUser>} />
              <Route path="/desk" element={<RequireUser><RequireIt><DeskQueuePage /></RequireIt></RequireUser>} />
              <Route path="/desk/:number" element={<RequireUser><RequireIt><DeskTicketPage /></RequireIt></RequireUser>} />
              <Route path="/desk/audit" element={<RequireUser><RequireItAdmin><AuditLogPage /></RequireItAdmin></RequireUser>} />
              <Route path="*" element={<Navigate to="/chat" replace />} />
            </Route>
          </Route>
        </Routes>
      </ErrorBoundary>
    </ToastProvider>
  );
}
