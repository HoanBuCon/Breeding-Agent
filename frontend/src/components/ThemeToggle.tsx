import { Monitor, Moon, Sparkles, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip } from "@/components/ui/tooltip";
import { isThemeMode } from "@/lib/theme";
import { useTheme } from "./ThemeProvider";

const OPTIONS = [
  { mode: "light", label: "Sáng", icon: Sun },
  { mode: "dark", label: "Tối", icon: Moon },
  { mode: "system", label: "Theo hệ thống", icon: Monitor },
] as const;

/** The choices, for a menu of their own or as a part of another. */
export function ThemeOptions() {
  const { mode, setMode, particles, setParticles } = useTheme();
  return (
    <>
      <DropdownMenuRadioGroup value={mode} onValueChange={(value) => isThemeMode(value) && setMode(value)}>
        {OPTIONS.map((option) => (
          <DropdownMenuRadioItem key={option.mode} value={option.mode}>
            <option.icon className="size-4" aria-hidden />
            {option.label}
          </DropdownMenuRadioItem>
        ))}
      </DropdownMenuRadioGroup>
      <DropdownMenuSeparator />
      <DropdownMenuCheckboxItem
        checked={particles}
        onCheckedChange={setParticles}
        onSelect={(event) => event.preventDefault() /* stays open, so the change is seen */}
      >
        <Sparkles className="size-4" aria-hidden /> Hiệu ứng hạt
      </DropdownMenuCheckboxItem>
    </>
  );
}

export function ThemeToggle() {
  const { resolved } = useTheme();
  const Icon = resolved === "dark" ? Moon : Sun;
  return (
    <DropdownMenu>
      <Tooltip content="Chế độ hiển thị">
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" aria-label="Chế độ hiển thị">
            <Icon className="size-4" aria-hidden />
          </Button>
        </DropdownMenuTrigger>
      </Tooltip>
      <DropdownMenuContent>
        <ThemeOptions />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
