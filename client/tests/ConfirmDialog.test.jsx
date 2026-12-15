import { describe, expect, it, vi } from "vitest";
import { fireEvent, render } from "@testing-library/react";
import ConfirmDialog from "../src/components/ConfirmDialog";

const renderDialog = (props) => {
  const onCancel = vi.fn();
  const view = render(
    <ConfirmDialog
      open title="Brisanje" confirmLabel="Obrisi" busyLabel="Brisanje..." onCancel={onCancel} onConfirm={() => {}}
      {...props}
    >
      <p>Da li ste sigurni?</p>
    </ConfirmDialog>
  );
  return { ...view, onCancel, dialog: view.container.querySelector("dialog") };
};

// Browser zatvori <dialog> sam (jsdom ne salje `close`, pa se salje rucno).
const closeByBrowser = (dialog) => {
  dialog.open = false;
  fireEvent(dialog, new Event("close"));
};

describe("ConfirmDialog", () => {
  it("otvara se kad je open", () => {
    const { dialog } = renderDialog();
    expect(dialog.open).toBe(true);
  });

  it("zatvaranje mimo cancel dogadjaja uskladuje stanje roditelja", () => {
    const { dialog, onCancel } = renderDialog();
    closeByBrowser(dialog);
    expect(onCancel).toHaveBeenCalledTimes(1);
  });

  it("dok akcija traje, dijalog zatvoren od browsera se ponovo otvara", () => {
    const { dialog, onCancel } = renderDialog({ busy: true });
    closeByBrowser(dialog);
    expect(dialog.open).toBe(true);
    expect(onCancel).not.toHaveBeenCalled();
  });

  it("zatvaranje od roditelja ne poziva onCancel", () => {
    const { dialog, onCancel, rerender } = renderDialog();
    rerender(
      <ConfirmDialog
        open={false} title="Brisanje" confirmLabel="Obrisi" busyLabel="Brisanje..." onCancel={onCancel}
        onConfirm={() => {}}
      />
    );
    expect(dialog.open).toBe(false);
    fireEvent(dialog, new Event("close")); // pravi browser salje `close` i posle close() iz koda
    expect(onCancel).not.toHaveBeenCalled();
  });
});
