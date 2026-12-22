import { useMemo, useState } from "react";
import { Check, ChevronsUpDown } from "lucide-react";
import { UserData } from "@/types/api";
import { Popover, PopoverContent, PopoverTrigger } from "../ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { cn } from "@/lib/utils";

const normalize = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

const displayName = (user: UserData) =>
  `${user.first_name ?? ""} ${user.last_name ?? ""}`.trim() ||
  user.username ||
  user.email;

export function UserSearchCombobox({
  users,
  selectedUser,
  onSelect,
  placeholder = "Seleccionar usuario",
}: {
  users: UserData[];
  selectedUser: UserData | null;
  onSelect: (user: UserData) => void;
  placeholder?: string;
}) {
  const [open, setOpen] = useState(false);
  const [searchValue, setSearchValue] = useState("");

  const filteredUsers = useMemo(() => {
    const words = normalize(searchValue).split(/\s+/).filter(Boolean);
    return users
      .filter((user) => {
        const text = normalize(
          `${displayName(user)} ${user.username ?? ""} ${user.email}`
        );
        return words.every((word) => text.includes(word));
      })
      .sort((a, b) =>
        displayName(a).localeCompare(displayName(b), "es", {
          sensitivity: "base",
        })
      );
  }, [users, searchValue]);

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setSearchValue("");
      }}
    >
      <PopoverTrigger asChild>
        <button
          type="button"
          role="combobox"
          aria-expanded={open}
          aria-label="Usuario asignado"
          className="flex h-9 w-full items-center justify-between rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2"
        >
          <span
            className={cn("truncate", !selectedUser && "text-muted-foreground")}
          >
            {selectedUser
              ? `${displayName(selectedUser)} (${selectedUser.email})`
              : placeholder}
          </span>
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        className="w-[var(--radix-popover-trigger-width)] min-w-[280px] p-0"
        // El Dialog bloquea el scroll fuera de su contenido (este popover va en un portal)
        onWheel={(e) => e.stopPropagation()}
        onTouchMove={(e) => e.stopPropagation()}
      >
        <Command shouldFilter={false}>
          <CommandInput
            placeholder="Buscar por nombre o email..."
            value={searchValue}
            onValueChange={setSearchValue}
          />
          <CommandList className="max-h-[240px] overflow-y-auto">
            <CommandEmpty>No se encontraron usuarios.</CommandEmpty>
            <CommandGroup>
              {filteredUsers.map((user) => (
                <CommandItem
                  key={user.id}
                  value={user.id}
                  onSelect={() => {
                    onSelect(user);
                    setOpen(false);
                    setSearchValue("");
                  }}
                >
                  <Check
                    className={cn(
                      "mr-2 h-4 w-4 shrink-0",
                      selectedUser?.id === user.id ? "opacity-100" : "opacity-0"
                    )}
                  />
                  <div className="flex min-w-0 flex-col">
                    <span className="truncate">{displayName(user)}</span>
                    <span className="truncate text-xs text-muted-foreground">
                      {user.email}
                    </span>
                  </div>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
