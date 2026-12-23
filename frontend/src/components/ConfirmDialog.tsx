import { useRef, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogTitle,
} from "@/components/ui/dialog";

interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: string;
  /** Names the action itself, not "OK" (UI_DESIGN 6). */
  confirmLabel: string;
  cancelLabel?: string;
  tone?: "primary" | "destructive";
  /** While true the dialog cannot be dismissed and the action cannot fire twice. */
  pending?: boolean;
  onConfirm: () => void;
  children?: ReactNode;
}

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  cancelLabel = "Hủy",
  tone = "primary",
  pending = false,
  onConfirm,
  children,
}: ConfirmDialogProps) {
  // Radix only restores focus to its own trigger; this dialog is opened by state from elsewhere.
  const opener = useRef<Element | null>(null);
  const guardedChange = (next: boolean) => {
    if (!pending) onOpenChange(next);
  };
  return (
    <Dialog open={open} onOpenChange={guardedChange}>
      <DialogContent
        onOpenAutoFocus={() => {
          opener.current = document.activeElement;
        }}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          if (opener.current instanceof HTMLElement) opener.current.focus();
        }}
      >
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
        {children}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="secondary" disabled={pending}>
              {cancelLabel}
            </Button>
          </DialogClose>
          <Button variant={tone === "destructive" ? "destructive" : "primary"} loading={pending} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
