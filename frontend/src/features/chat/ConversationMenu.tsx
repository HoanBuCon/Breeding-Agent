import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Pencil, Pin, PinOff } from "lucide-react";
import { useState, type ReactNode } from "react";
import { api } from "@/api/endpoints";
import { queryKeys } from "@/api/queryKeys";
import type { ConversationListItem } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { InlineError } from "@/components/States";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { FormField } from "@/components/ui/form-field";
import { Input } from "@/components/ui/input";
import { useToast } from "@/components/ui/toast";
import { CONVERSATION_TITLE_MAX_CHARS } from "@/lib/limits";

export const NEW_CONVERSATION_LABEL = "Hội thoại mới";

export const conversationName = (item: ConversationListItem | undefined) =>
  item?.title || item?.preview || NEW_CONVERSATION_LABEL;

function RenameDialog({ item, onClose }: { item: ConversationListItem; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(item.title ?? "");
  const rename = useMutation({
    mutationFn: () => api.renameConversation(item.public_id, title.trim()),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: queryKeys.conversations });
      onClose();
    },
  });
  const save = () => !rename.isPending && rename.mutate();
  return (
    <ConfirmDialog
      open
      onOpenChange={(open) => !open && onClose()}
      title="Đặt lại tên hội thoại"
      description="Tên chỉ hiện trong danh sách của bạn. Để trống thì dùng lại câu mở đầu."
      confirmLabel="Lưu tên"
      pending={rename.isPending}
      onConfirm={save}
    >
      <InlineError error={rename.error} />
      <form
        onSubmit={(event) => {
          event.preventDefault();
          save();
        }}
      >
        <FormField label="Tên hội thoại" hideLabel>
          {(control) => (
            <Input
              {...control}
              autoFocus
              autoComplete="off"
              maxLength={CONVERSATION_TITLE_MAX_CHARS}
              placeholder={item.preview || NEW_CONVERSATION_LABEL}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          )}
        </FormField>
      </form>
    </ConfirmDialog>
  );
}

/** What a person can do with a conversation of theirs; `children` is the button that opens it. */
export function ConversationMenu({ item, children }: { item: ConversationListItem; children: ReactNode }) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const [renaming, setRenaming] = useState(false);
  const pin = useMutation({
    mutationFn: () => api.pinConversation(item.public_id, !item.pinned),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.conversations }),
    onError: () => toast.show({ message: "Chưa ghim được hội thoại. Hãy thử lại." }),
  });
  const PinIcon = item.pinned ? PinOff : Pin;
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>{children}</DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          <DropdownMenuItem disabled={pin.isPending} onSelect={() => pin.mutate()}>
            <PinIcon className="size-4" aria-hidden /> {item.pinned ? "Bỏ ghim" : "Ghim"}
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => setRenaming(true)}>
            <Pencil className="size-4" aria-hidden /> Đặt lại tên
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {renaming && <RenameDialog item={item} onClose={() => setRenaming(false)} />}
    </>
  );
}
