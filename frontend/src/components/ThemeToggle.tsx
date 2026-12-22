import { Monitor, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip } from "@/components/ui/tooltip";
import { isThemeMode } from "@/lib/theme";
import { useTheme } from "./ThemeProvider";

const OPTIONS = [
  { mode: "light", label: "Sáng" },
  { mode: "dark", label: "Tối" },
  { mode: "system", label: "Theo hệ thống" },
] as const;

export function ThemeToggle() {
  const { mode, resolved, setMode } = useTheme();
  const Icon = resolved === "dark" ? Moon : Sun;
  return (
    <DropdownMenu>
      <Tooltip content="Chế độ hiển thị">
        <DropdownMenuTrigger asChild>
          <Button variant="shell" size="icon" aria-label="Chế độ hiển thị">
            <Icon className="size-4" aria-hidden />
          </Button>
        </DropdownMenuTrigger>
      </Tooltip>
      <DropdownMenuContent>
        <DropdownMenuRadioGroup value={mode} onValueChange={(value) => isThemeMode(value) && setMode(value)}>
          {OPTIONS.map((option) => (
            <DropdownMenuRadioItem key={option.mode} value={option.mode}>
              {option.mode === "system" && <Monitor className="size-4" aria-hidden />}
              {option.label}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
