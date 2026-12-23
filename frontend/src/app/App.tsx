import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { Layout } from "@/app/Layout";
import { PageLoading } from "@/components/States";
import { BannerLayout } from "@/components/SystemBanner";
import { ToastProvider } from "@/components/ui/toast";
import { ApprovalPage } from "@/features/approvals/ApprovalPage";
import { ApprovalsPage } from "@/features/approvals/ApprovalsPage";
import { ChangePasswordPage } from "@/features/auth/ChangePasswordPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RequireIt, RequireItAdmin, RequireUser } from "@/features/auth/session";
import { ChatPage } from "@/features/chat/ChatPage";
import { HomePage } from "@/features/home/HomePage";
import { MyTicketPage } from "@/features/tickets/MyTicketPage";
import { MyTicketsPage } from "@/features/tickets/MyTicketsPage";
import { ROUTES } from "@/lib/routes";

// The IT portal and the phone simulator are loaded on first visit: most users never open them.
const DeskQueuePage = lazy(() =>
  import("@/features/desk/DeskQueuePage").then((page) => ({ default: page.DeskQueuePage })),
);
const DeskTicketPage = lazy(() =>
  import("@/features/desk/DeskTicketPage").then((page) => ({ default: page.DeskTicketPage })),
);
const AuditLogPage = lazy(() =>
  import("@/features/audit/AuditLogPage").then((page) => ({ default: page.AuditLogPage })),
);
const TraceListPage = lazy(() =>
  import("@/features/trace/TraceListPage").then((page) => ({ default: page.TraceListPage })),
);
const TraceDetailPage = lazy(() =>
  import("@/features/trace/TraceDetailPage").then((page) => ({ default: page.TraceDetailPage })),
);
const LockedAccountsPage = lazy(() =>
  import("@/features/security/LockedAccountsPage").then((page) => ({ default: page.LockedAccountsPage })),
);
const SyncPage = lazy(() => import("@/features/sync/SyncPage").then((page) => ({ default: page.SyncPage })));
const PeoplePage = lazy(() => import("@/features/people/PeoplePage").then((page) => ({ default: page.PeoplePage })));
const MyAccessPage = lazy(() =>
  import("@/features/access/MyAccessPage").then((page) => ({ default: page.MyAccessPage })),
);
const PhonePage = lazy(() => import("@/features/phone/PhonePage").then((page) => ({ default: page.PhonePage })));

const TRACE_HINT = "Trace hội thoại chỉ quản trị IT xem được. Nếu cần tra cứu, hãy nhờ quản trị IT.";

export function App() {
  const { pathname } = useLocation();
  return (
    <ToastProvider>
      <ErrorBoundary key={pathname}>
        <Routes>
          <Route
            path={`${ROUTES.phone}/:token`}
            element={
              <Suspense fallback={<PageLoading />}>
                <PhonePage />
              </Suspense>
            }
          />
          <Route element={<Layout />}>
            <Route element={<BannerLayout />}>
              <Route path={ROUTES.home} element={<HomePage />} />
              <Route path={ROUTES.login} element={<LoginPage />} />
              <Route path={`${ROUTES.chat}/:publicId?`} element={<ChatPage />} />
              <Route
                path={ROUTES.changePassword}
                element={
                  <RequireUser>
                    <ChangePasswordPage />
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.tickets}
                element={
                  <RequireUser>
                    <MyTicketsPage />
                  </RequireUser>
                }
              />
              <Route
                path={`${ROUTES.tickets}/:number`}
                element={
                  <RequireUser>
                    <MyTicketPage />
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.approvals}
                element={
                  <RequireUser>
                    <ApprovalsPage />
                  </RequireUser>
                }
              />
              <Route
                path={`${ROUTES.approvals}/:number`}
                element={
                  <RequireUser>
                    <ApprovalPage />
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.people}
                element={
                  <RequireUser>
                    <PeoplePage />
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.access}
                element={
                  <RequireUser>
                    <MyAccessPage />
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.desk}
                element={
                  <RequireUser>
                    <RequireIt>
                      <DeskQueuePage />
                    </RequireIt>
                  </RequireUser>
                }
              />
              <Route
                path={`${ROUTES.desk}/:number`}
                element={
                  <RequireUser>
                    <RequireIt>
                      <DeskTicketPage />
                    </RequireIt>
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.audit}
                element={
                  <RequireUser>
                    <RequireItAdmin hint="Nhật ký kiểm toán chỉ quản trị IT xem được. Nếu cần tra cứu, hãy nhờ quản trị IT.">
                      <AuditLogPage />
                    </RequireItAdmin>
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.trace}
                element={
                  <RequireUser>
                    <RequireItAdmin hint={TRACE_HINT}>
                      <TraceListPage />
                    </RequireItAdmin>
                  </RequireUser>
                }
              />
              <Route
                path={`${ROUTES.trace}/:publicId`}
                element={
                  <RequireUser>
                    <RequireItAdmin hint={TRACE_HINT}>
                      <TraceDetailPage />
                    </RequireItAdmin>
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.lockedAccounts}
                element={
                  <RequireUser>
                    <RequireItAdmin hint="Chỉ quản trị IT mở khóa được tài khoản đang bị giữ vì lý do bảo mật.">
                      <LockedAccountsPage />
                    </RequireItAdmin>
                  </RequireUser>
                }
              />
              <Route
                path={ROUTES.sync}
                element={
                  <RequireUser>
                    <RequireItAdmin hint="Chỉ quản trị IT xem được tình trạng đồng bộ với hệ thống ticket bên ngoài.">
                      <SyncPage />
                    </RequireItAdmin>
                  </RequireUser>
                }
              />
              <Route path="*" element={<Navigate to={ROUTES.home} replace />} />
            </Route>
          </Route>
        </Routes>
      </ErrorBoundary>
    </ToastProvider>
  );
}
