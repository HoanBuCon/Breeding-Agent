import { FileText, FlaskConical, Network, Smartphone } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useSignInMethod } from "@/features/auth/session";
import { ROUTES } from "@/lib/routes";

export const DEMO_MENU = { label: "Demo", icon: FlaskConical } as const;

const PAGES = [
  { to: ROUTES.demoPhones, label: "Danh sách điện thoại", icon: Smartphone },
  { to: ROUTES.demoDocuments, label: "Tài liệu nội bộ", icon: FileText },
  { to: ROUTES.demoRights, label: "Cây phân quyền", icon: Network },
] as const;

/** The pages, for the menu of the sidebar and the one of the header. */
export function DemoOptions() {
  return PAGES.map((page) => (
    <DropdownMenuItem key={page.to} asChild>
      <Link to={page.to}>
        <page.icon className="size-4" aria-hidden /> {page.label}
      </Link>
    </DropdownMenuItem>
  ));
}

/** In the header of a phone and of the sign-in page. */
export function HeaderDemoMenu() {
  const { demoMode } = useSignInMethod();
  if (!demoMode) return null;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm">
          <DEMO_MENU.icon className="size-4" aria-hidden /> {DEMO_MENU.label}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DemoOptions />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
