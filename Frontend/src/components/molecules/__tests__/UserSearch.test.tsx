import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, expect, it, vi } from "vitest";
import type { UserData } from "@/types/api";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { UserSearchCombobox } from "../UserSearch";

beforeAll(() => {
  // jsdom no implementa estas APIs que usa cmdk/radix
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  );
  Element.prototype.scrollIntoView = () => {};
});

const users = [
  { id: "1", first_name: "José", last_name: "Pérez", email: "jp@test.com" },
  { id: "2", first_name: "Ana", last_name: "López", email: "ana@test.com" },
] as UserData[];

it("busca sin acentos y selecciona dentro de un diálogo", async () => {
  const user = userEvent.setup();
  const onSelect = vi.fn();
  render(
    <Dialog open>
      <DialogContent aria-describedby={undefined}>
        <DialogTitle>Cotización</DialogTitle>
        <UserSearchCombobox
          users={users}
          selectedUser={null}
          onSelect={onSelect}
        />
      </DialogContent>
    </Dialog>
  );

  await user.click(screen.getByRole("combobox", { name: "Usuario asignado" }));
  await user.type(
    screen.getByPlaceholderText("Buscar por nombre o email..."),
    "perez jose"
  );

  expect(screen.queryByText("Ana López")).toBeNull();
  await user.click(screen.getByText("José Pérez"));
  expect(onSelect).toHaveBeenCalledWith(users[0]);
});
