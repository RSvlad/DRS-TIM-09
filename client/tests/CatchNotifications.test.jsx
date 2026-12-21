import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import CatchNotifications from "../src/components/CatchNotifications";

const mocks = vi.hoisted(() => ({ subscribe: vi.fn(), info: vi.fn() }));
vi.mock("../src/hooks/useSocketEvent", () => ({ useSocketEvent: mocks.subscribe }));
vi.mock("../src/hooks/useToast", () => ({ useToast: () => ({ info: mocks.info }) }));

describe("obavestenje o ulovu", () => {
  it("prikazuje ribolovca, vrstu i lokaciju iz dogadjaja", () => {
    render(<CatchNotifications />);
    const [event, handler] = mocks.subscribe.mock.calls[0];
    expect(event).toBe("catch_created");
    handler({ user: { first_name: "Petar", last_name: "Petrovic" }, species: { name: "som" }, location: { name: "Dunav" } });
    expect(mocks.info).toHaveBeenCalledWith("Petar Petrovic je zabelezio ulov (som) na lokaciji Dunav.");
  });
});
