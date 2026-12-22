import { Link, Navigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Loading } from "@/components/States";
import { CHANGE_PASSWORD_PATH, useMe } from "@/features/auth/session";
import { AskBox } from "./AskBox";
import { MyWork } from "./MyWork";
import { SIGNED_IN_SUGGESTIONS, VISITOR_SUGGESTIONS } from "./suggestions";

const PATH_STEPS = [
  "Bạn mô tả vấn đề bằng lời thường.",
  "Trợ lý đối chiếu quy định, làm ngay việc đủ điều kiện.",
  "Cần người duyệt hoặc IT thì chuyển tiếp, bạn theo dõi bằng mã ticket.",
];

export function HomePage() {
  const me = useMe();
  if (me.isPending) return <Loading />;
  const user = me.data ?? null;
  if (user?.must_change_password) return <Navigate to={CHANGE_PASSWORD_PATH} replace />;

  return (
    <div className="flex min-h-(--page-height) flex-col">
      {/* The one place colour fills a surface: it holds the only thing the page asks the person to do. */}
      <div data-brand-band className="bg-brand px-4 py-6 text-brand-foreground md:py-8 lg:px-8">
        <div className="flex max-w-6xl items-center justify-between gap-8">
          <div className="flex w-full max-w-3xl min-w-0 flex-col gap-4">
            <h1 className="text-2xl font-semibold text-balance md:text-3xl">Bạn đang cần IT giúp việc gì?</h1>
            <AskBox suggestions={user ? SIGNED_IN_SUGGESTIONS : VISITOR_SUGGESTIONS} />
          </div>
          <ol aria-label="Yêu cầu của bạn đi như thế nào" className="hidden w-72 shrink-0 flex-col text-cell xl:flex">
            {PATH_STEPS.map((step, index) => (
              <li key={step} className="relative flex gap-3 pb-4 last:pb-0">
                {index < PATH_STEPS.length - 1 && <span aria-hidden className="absolute top-6 bottom-0 left-3 w-px bg-brand-muted" />}
                <span aria-hidden className="flex size-6 shrink-0 items-center justify-center rounded-full border border-brand-muted tabular-nums">
                  {index + 1}
                </span>
                <span className="pt-0.5">{step}</span>
              </li>
            ))}
          </ol>
        </div>
      </div>
      {user ? (
        <MyWork me={user} className="grid max-w-6xl grid-cols-1 items-start gap-x-8 gap-y-6 px-4 py-4 md:auto-cols-fr md:grid-flow-col md:grid-cols-none lg:px-8" />
      ) : (
        <div className="flex flex-wrap content-start items-center gap-3 px-4 py-4 lg:px-8">
          <p className="text-muted-foreground">Đăng nhập để xem ticket của bạn và yêu cầu chờ bạn duyệt.</p>
          <Button asChild variant="outline">
            <Link to="/login">Đăng nhập</Link>
          </Button>
        </div>
      )}
    </div>
  );
}
