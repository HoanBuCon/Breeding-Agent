import { Link, Navigate } from "react-router-dom";
import { Loading } from "@/components/States";
import { CHANGE_PASSWORD_PATH, useMe } from "@/features/auth/session";
import { AskBox } from "./AskBox";
import { ParticleField } from "./ParticleField";
import { SIGNED_IN_SUGGESTIONS, VISITOR_SUGGESTIONS } from "./suggestions";
import { WorkSummary } from "./WorkSummary";

export function HomePage() {
  const me = useMe();
  if (me.isPending) return <Loading />;
  const user = me.data ?? null;
  if (user?.must_change_password) return <Navigate to={CHANGE_PASSWORD_PATH} replace />;

  return (
    <div className="relative isolate flex min-h-(--page-height) flex-col items-center justify-center overflow-hidden px-(--page-gutter) py-8">
      <ParticleField />
      <div className="flex w-full max-w-180 flex-col gap-4">
        <h1 className="text-center text-2xl font-semibold text-balance md:text-3xl">Bạn đang cần IT giúp việc gì?</h1>
        <AskBox suggestions={user ? SIGNED_IN_SUGGESTIONS : VISITOR_SUGGESTIONS} />
        {user ? (
          <WorkSummary me={user} />
        ) : (
          <p className="text-center text-cell text-muted-foreground">
            <Link to="/login" className="link text-foreground">
              Đăng nhập
            </Link>{" "}
            để xem ticket của bạn và yêu cầu chờ bạn duyệt.
          </p>
        )}
      </div>
    </div>
  );
}
