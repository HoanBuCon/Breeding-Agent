import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { AccessRevoked, MyAccess } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { PageHeader, PageShell } from "@/components/PageShell";
import { EmptyState, ErrorState, InlineError, TableSkeleton } from "@/components/States";
import { Button } from "@/components/ui/button";
import { Table, TableCell, TableHead, TableRow } from "@/components/ui/table";
import { useToast } from "@/components/ui/toast";
import { formatDateTime } from "@/lib/format";
import { labelFrom, subcategoryLabel, type LabelTable } from "@/lib/labels";

const WIDE_ONLY = "max-md:hidden";
const SOURCE_LABEL: LabelTable = {
  seed: "Cấp sẵn",
  self_service: "Tự phục vụ",
  approval: "Được phê duyệt",
  jml: "Nhân sự",
  portal: "IT cấp",
  directory: "Có sẵn trên hệ thống tài khoản",
};

function nameOf(access: MyAccess): string {
  return access.resource_name ?? access.group_name;
}

/** Only a confirmed removal may say it is done. */
function revokeMessage(name: string, done: AccessRevoked): string {
  switch (done.status) {
    case "pending":
      return `Đã ghi nhận yêu cầu gỡ quyền ${name}, chưa gỡ xong. Hệ thống sẽ tự làm tiếp.`;
    case "failed":
      return `Chưa gỡ được quyền ${name}. Bộ phận IT đã nhận ticket ${done.ticket_number}.`;
    case "manual":
      return `Chưa gỡ quyền ${name}: tài khoản đặc quyền, bộ phận IT sẽ làm tay theo ticket ${done.ticket_number}.`;
    default:
      return `Đã gỡ quyền ${name}. Ticket ${done.ticket_number}.`;
  }
}

function RevokeDialog({ access, code, onClose }: { access: MyAccess; code: string; onClose: () => void }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const revoke = useMutation({
    mutationFn: () => api.revokeAccess(code),
    onSuccess: (done) => {
      toast.show({ message: revokeMessage(nameOf(access), done) });
      onClose();
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: queryKeys.myAccess }),
  });
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Gỡ quyền ${code}?`}
      description={`Bạn sẽ không còn truy cập được ${nameOf(access)}. Muốn dùng lại phải yêu cầu cấp quyền, có thể cần phê duyệt.`}
      confirmLabel="Gỡ quyền"
      tone="destructive"
      pending={revoke.isPending}
      onConfirm={() => revoke.mutate()}
    >
      <InlineError error={revoke.error} />
    </ConfirmDialog>
  );
}

function AccessTable({ items, onRevoke }: { items: MyAccess[]; onRevoke: (access: MyAccess) => void }) {
  return (
    <Table label="Nhóm và tài nguyên của tôi">
      <thead>
        <tr>
          <TableHead>Tài nguyên hoặc nhóm</TableHead>
          <TableHead className={WIDE_ONLY}>Mã</TableHead>
          <TableHead className={WIDE_ONLY}>Loại</TableHead>
          <TableHead className={WIDE_ONLY}>Nguồn cấp</TableHead>
          <TableHead className={WIDE_ONLY}>Ngày cấp</TableHead>
          <TableHead className={WIDE_ONLY}>Hết hạn</TableHead>
          <TableHead>Thao tác</TableHead>
        </tr>
      </thead>
      <tbody>
        {items.map((access) => (
          <TableRow key={`${access.group_code}-${access.resource_code}`}>
            <TableCell>
              {nameOf(access)}
              <span className="block text-xs text-muted-foreground md:hidden">
                {access.resource_code ?? access.group_code}
                {access.expires_at && `, hết hạn ${formatDateTime(access.expires_at)}`}
              </span>
            </TableCell>
            <TableCell className={WIDE_ONLY}>{access.resource_code ?? access.group_code}</TableCell>
            <TableCell className={WIDE_ONLY}>
              {access.resource_type ? subcategoryLabel(access.resource_type) : "Nhóm phòng ban"}
            </TableCell>
            <TableCell className={WIDE_ONLY}>{labelFrom(SOURCE_LABEL, access.granted_via)}</TableCell>
            <TableCell className={`${WIDE_ONLY} tabular-nums`}>{formatDateTime(access.granted_at)}</TableCell>
            <TableCell className={`${WIDE_ONLY} tabular-nums`}>
              {access.expires_at ? formatDateTime(access.expires_at) : "Không"}
            </TableCell>
            <TableCell>
              {access.removal_pending ? (
                <span className="text-muted-foreground">Đang gỡ</span>
              ) : access.removable ? (
                <Button
                  variant="destructive"
                  size="row"
                  aria-label={`Gỡ quyền ${access.resource_code}`}
                  onClick={() => onRevoke(access)}
                >
                  Gỡ quyền
                </Button>
              ) : (
                <span className="text-muted-foreground">Mặc định</span>
              )}
            </TableCell>
          </TableRow>
        ))}
      </tbody>
    </Table>
  );
}

export function MyAccessPage() {
  const [revoking, setRevoking] = useState<MyAccess | null>(null);
  const mine = useQuery({ queryKey: queryKeys.myAccess, queryFn: api.myAccess });
  return (
    <PageShell>
      <PageHeader
        title="Quyền của tôi"
        description="Các nhóm và tài nguyên bạn đang có. Quyền mặc định của phòng và toàn công ty không tự gỡ được."
      />
      {mine.isPending && <TableSkeleton columns={7} />}
      {mine.isError && <ErrorState error={mine.error} onRetry={() => void mine.refetch()} />}
      {mine.data?.length === 0 && <EmptyState title="Bạn chưa có quyền nào." />}
      {mine.data && mine.data.length > 0 && <AccessTable items={mine.data} onRevoke={setRevoking} />}
      {revoking?.resource_code && (
        <RevokeDialog access={revoking} code={revoking.resource_code} onClose={() => setRevoking(null)} />
      )}
    </PageShell>
  );
}
