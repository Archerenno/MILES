import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { NumberField, TextField } from "./fields";
import { ListEditor } from "./ListEditor";

interface Room {
  id: string;
  name: string;
  minutes: number | null;
}

interface Floor {
  id: string;
  name: string;
  rooms: Room[];
}

const room = (name: string): Room => ({ id: `id-${name}`, name, minutes: 5 });
const onChange = vi.fn();
let user: UserEvent;
let added = 0;

beforeEach(() => {
  onChange.mockReset();
  user = userEvent.setup();
  added = 0;
});

function RoomList({
  label,
  rooms,
  onRoomsChange,
}: {
  label: string;
  rooms: Room[];
  onRoomsChange: (rooms: Room[]) => void;
}) {
  return (
    <ListEditor
      label={label}
      itemLabel="room"
      items={rooms}
      getKey={(item) => item.id}
      createItem={() => ({ id: `new-${++added}`, name: "", minutes: null })}
      onChange={onRoomsChange}
      renderItem={(item, onItemChange) => (
        <>
          <TextField
            label="Name"
            value={item.name}
            onChange={(name) => onItemChange({ ...item, name })}
          />
          <NumberField
            label="Minutes"
            value={item.minutes}
            onChange={(minutes) => onItemChange({ ...item, minutes })}
          />
        </>
      )}
    />
  );
}

function Rooms({ names }: { names: string[] }) {
  const [rooms, setRooms] = useState(() => names.map(room));
  return (
    <RoomList
      label="Rooms"
      rooms={rooms}
      onRoomsChange={(changed) => {
        onChange(changed);
        setRooms(changed);
      }}
    />
  );
}

function Floors({ initial }: { initial: Floor[] }) {
  const [floors, setFloors] = useState(initial);
  return (
    <ListEditor
      label="Floors"
      itemLabel="floor"
      items={floors}
      getKey={(floor) => floor.id}
      createItem={() => ({ id: `new-${++added}`, name: "", rooms: [] })}
      onChange={setFloors}
      renderItem={(floor, onFloorChange) => (
        <>
          <TextField
            label="Floor name"
            value={floor.name}
            onChange={(name) => onFloorChange({ ...floor, name })}
          />
          <RoomList
            label={`Rooms of ${floor.name}`}
            rooms={floor.rooms}
            onRoomsChange={(rooms) => onFloorChange({ ...floor, rooms })}
          />
        </>
      )}
    />
  );
}

const list = (label = "Rooms") => within(screen.getByRole("group", { name: label }));
const button = (name: string, label?: string) => list(label).getByRole("button", { name });
const nameFields = (label?: string) => list(label).queryAllByLabelText<HTMLInputElement>("Name");
const names = (label?: string) => nameFields(label).map((field) => field.value);

function nameField(name: string, label?: string): HTMLInputElement {
  const field = nameFields(label).find(({ value }) => value === name);
  if (!field) {
    throw new Error(`No row named ${name}`);
  }
  return field;
}

/** Tabs to the element, so every test also proves that the keyboard reaches it. */
async function tabTo(element: HTMLElement) {
  for (let presses = 0; presses < 60; presses++) {
    if (document.activeElement === element) {
      return;
    }
    await user.tab();
  }
  throw new Error("Tab never reached the element");
}

describe("ListEditor", () => {
  it("is a group named by its label, with ordered rows and named buttons", () => {
    render(<Rooms names={["Kitchen", "Hallway"]} />);

    expect(names()).toEqual(["Kitchen", "Hallway"]);
    expect(
      list()
        .getAllByRole("button")
        .map((item) => item.getAttribute("aria-label") ?? item.textContent),
    ).toEqual([
      "Move room 1 up",
      "Move room 1 down",
      "Remove room 1",
      "Move room 2 up",
      "Move room 2 down",
      "Remove room 2",
      "Add room",
    ]);
  });

  it("gives an edited item in its place", async () => {
    render(<Rooms names={["Kitchen", "Hallway"]} />);

    await tabTo(nameField("Hallway"));
    await user.keyboard("{End}s");

    expect(names()).toEqual(["Kitchen", "Hallways"]);
  });

  describe("add", () => {
    it.each([{ before: ["Kitchen", "Hallway"] }, { before: [] }])(
      "appends to $before and goes to the new row's first field",
      async ({ before }) => {
        render(<Rooms names={before} />);

        await tabTo(button("Add room"));
        await user.keyboard("{Enter}");

        expect(names()).toEqual([...before, ""]);
        expect(nameFields().at(-1)).toHaveFocus();

        await user.keyboard("Loft");
        expect(names()).toEqual([...before, "Loft"]);
      },
    );
  });

  describe("remove", () => {
    it.each([
      { position: 1, left: ["Hallway", "Loft"], next: "Hallway" },
      { position: 2, left: ["Kitchen", "Loft"], next: "Loft" },
    ])("goes to the row that takes the place of row $position", async ({ position, left, next }) => {
      render(<Rooms names={["Kitchen", "Hallway", "Loft"]} />);

      await tabTo(button(`Remove room ${position}`));
      await user.keyboard("{Enter}");

      expect(names()).toEqual(left);
      expect(nameField(next)).toHaveFocus();
    });

    it.each([{ before: ["Kitchen", "Hallway"] }, { before: ["Kitchen"] }])(
      "goes to the add button after the last row of $before",
      async ({ before }) => {
        render(<Rooms names={before} />);

        await tabTo(button(`Remove room ${before.length}`));
        await user.keyboard("{Enter}");

        expect(names()).toEqual(before.slice(0, -1));
        expect(button("Add room")).toHaveFocus();
      },
    );
  });

  describe("move by button", () => {
    it("moves down to the edge and stops there, keeping focus", async () => {
      render(<Rooms names={["Kitchen", "Hallway", "Loft"]} />);
      const pressed = button("Move room 1 down");
      await tabTo(pressed);

      await user.keyboard("{Enter}");
      expect(names()).toEqual(["Hallway", "Kitchen", "Loft"]);
      expect(pressed).toHaveFocus();
      expect(pressed).toHaveAccessibleName("Move room 2 down");
      expect(pressed).not.toHaveAttribute("aria-disabled");

      await user.keyboard(" ");
      expect(names()).toEqual(["Hallway", "Loft", "Kitchen"]);
      expect(pressed).toHaveFocus();
      expect(pressed).toHaveAttribute("aria-disabled", "true");

      onChange.mockReset();
      await user.keyboard("{Enter}");
      expect(onChange).not.toHaveBeenCalled();
      expect(pressed).toHaveFocus();
    });

    it("moves up to the edge and stops there, keeping focus", async () => {
      render(<Rooms names={["Kitchen", "Hallway"]} />);
      const pressed = button("Move room 2 up");
      await tabTo(pressed);

      await user.keyboard("{Enter}");
      expect(names()).toEqual(["Hallway", "Kitchen"]);
      expect(pressed).toHaveFocus();
      expect(pressed).toHaveAccessibleName("Move room 1 up");
      expect(pressed).toHaveAttribute("aria-disabled", "true");

      onChange.mockReset();
      await user.keyboard("{Enter}");
      expect(onChange).not.toHaveBeenCalled();
      expect(pressed).toHaveFocus();
    });
  });

  describe("move by Alt+Up and Alt+Down", () => {
    it("moves the row being edited and stays in its field", async () => {
      render(<Rooms names={["Kitchen", "Hallway", "Loft"]} />);
      const field = nameField("Kitchen");
      await tabTo(field);

      await user.keyboard("{Alt>}{ArrowDown}{ArrowDown}{/Alt}");
      expect(names()).toEqual(["Hallway", "Loft", "Kitchen"]);
      expect(field).toHaveFocus();

      await user.keyboard("{Alt>}{ArrowUp}{/Alt}");
      expect(names()).toEqual(["Hallway", "Kitchen", "Loft"]);
      expect(field).toHaveFocus();
      expect(field).toHaveValue("Kitchen");
    });

    it("works from a row's button", async () => {
      render(<Rooms names={["Kitchen", "Hallway"]} />);
      const remove = button("Remove room 2");
      await tabTo(remove);

      await user.keyboard("{Alt>}{ArrowUp}{/Alt}");

      expect(names()).toEqual(["Hallway", "Kitchen"]);
      expect(remove).toHaveFocus();
      expect(remove).toHaveAccessibleName("Remove room 1");
    });

    it("moves the row from a number field without stepping the number", async () => {
      render(<Rooms names={["Kitchen", "Hallway"]} />);
      const minutes = list().getAllByLabelText("Minutes")[0] as HTMLInputElement;
      await tabTo(minutes);

      await user.keyboard("{Alt>}{ArrowDown}{/Alt}");

      expect(names()).toEqual(["Hallway", "Kitchen"]);
      expect(minutes).toHaveFocus();
      expect(minutes).toHaveValue(5);
    });

    it.each([
      { row: "Kitchen", key: "ArrowUp" },
      { row: "Hallway", key: "ArrowDown" },
    ])("does nothing with $key at the edge", async ({ row, key }) => {
      render(<Rooms names={["Kitchen", "Hallway"]} />);
      await tabTo(nameField(row));

      await user.keyboard(`{Alt>}{${key}}{/Alt}`);

      expect(onChange).not.toHaveBeenCalled();
      expect(nameField(row)).toHaveFocus();
    });

    it.each([
      "{ArrowUp}",
      "{Control>}{Alt>}{ArrowUp}{/Alt}{/Control}",
      "{Shift>}{Alt>}{ArrowUp}{/Alt}{/Shift}",
      "{Meta>}{Alt>}{ArrowUp}{/Alt}{/Meta}",
    ])("ignores %s", async (keys) => {
      render(<Rooms names={["Kitchen", "Hallway"]} />);
      await tabTo(nameField("Hallway"));

      await user.keyboard(keys);

      expect(onChange).not.toHaveBeenCalled();
    });
  });

  it("doesn't move focus on a later render when the parent ignores a change", async () => {
    const show = (other: string) => (
      <>
        <ListEditor
          label="Rooms"
          itemLabel="room"
          items={[room("Kitchen")]}
          getKey={(item) => item.id}
          createItem={() => room("Loft")}
          onChange={onChange}
          renderItem={(item) => <TextField label="Name" value={item.name} onChange={() => {}} />}
        />
        <TextField label="Other" value={other} onChange={() => {}} />
      </>
    );
    const { rerender } = render(show(""));
    await tabTo(button("Add room"));
    await user.keyboard("{Enter}");
    expect(onChange).toHaveBeenCalledOnce();

    await tabTo(screen.getByLabelText("Other"));
    rerender(show("changed"));

    expect(screen.getByLabelText("Other")).toHaveFocus();
  });

  it.each(["ArrowUp", "ArrowDown"])("keeps Alt+%s from the browser, also at the edge", (key) => {
    render(<Rooms names={["Kitchen"]} />);

    // fireEvent returns false when the default action was prevented.
    expect(fireEvent.keyDown(nameField("Kitchen"), { key, altKey: true })).toBe(false);
    expect(fireEvent.keyDown(nameField("Kitchen"), { key })).toBe(true);
  });

  describe("nested", () => {
    const ground = "Rooms of Ground";
    const upper = "Rooms of Upper";
    const floorNames = () =>
      screen.getAllByLabelText<HTMLInputElement>("Floor name").map(({ value }) => value);

    beforeEach(() => {
      render(
        <Floors
          initial={[
            { id: "ground", name: "Ground", rooms: [room("Kitchen"), room("Hallway")] },
            { id: "upper", name: "Upper", rooms: [room("Loft")] },
          ]}
        />,
      );
    });

    it("moves only the inner row, and nothing at the inner edge", async () => {
      const field = nameField("Kitchen", ground);
      await tabTo(field);

      await user.keyboard("{Alt>}{ArrowDown}{/Alt}");
      expect(names(ground)).toEqual(["Hallway", "Kitchen"]);
      expect(floorNames()).toEqual(["Ground", "Upper"]);
      expect(field).toHaveFocus();

      await user.keyboard("{Alt>}{ArrowDown}{/Alt}");
      expect(names(ground)).toEqual(["Hallway", "Kitchen"]);
      expect(floorNames()).toEqual(["Ground", "Upper"]);
      expect(field).toHaveFocus();
    });

    it("moves an outer row with its inner list", async () => {
      const field = screen.getAllByLabelText("Floor name")[0] as HTMLElement;
      await tabTo(field);

      await user.keyboard("{Alt>}{ArrowDown}{/Alt}");

      expect(floorNames()).toEqual(["Upper", "Ground"]);
      expect(names(ground)).toEqual(["Kitchen", "Hallway"]);
      expect(field).toHaveFocus();
    });

    it("adds to the inner list", async () => {
      await tabTo(button("Add room", ground));
      await user.keyboard("{Enter}");

      expect(names(ground)).toEqual(["Kitchen", "Hallway", ""]);
      expect(names(upper)).toEqual(["Loft"]);
      expect(nameFields(ground).at(-1)).toHaveFocus();
    });

    it("removes from the inner list", async () => {
      await tabTo(button("Remove room 1", ground));
      await user.keyboard("{Enter}");
      expect(names(ground)).toEqual(["Hallway"]);
      expect(nameField("Hallway", ground)).toHaveFocus();

      await tabTo(button("Remove room 1", ground));
      await user.keyboard("{Enter}");
      expect(names(ground)).toEqual([]);
      expect(button("Add room", ground)).toHaveFocus();
      expect(floorNames()).toEqual(["Ground", "Upper"]);
    });

    it("moves an inner row by button", async () => {
      const pressed = button("Move room 2 up", ground);
      await tabTo(pressed);
      await user.keyboard("{Enter}");

      expect(names(ground)).toEqual(["Hallway", "Kitchen"]);
      expect(floorNames()).toEqual(["Ground", "Upper"]);
      expect(pressed).toHaveFocus();
    });

    it("goes to the next outer row's first field after an outer row is removed", async () => {
      await tabTo(button("Remove floor 1", "Floors"));
      await user.keyboard("{Enter}");

      expect(floorNames()).toEqual(["Upper"]);
      expect(screen.getByLabelText("Floor name")).toHaveFocus();
    });
  });
});
