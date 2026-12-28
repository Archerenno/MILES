import type { RotationDefinition, RotationItem } from "../../../api/systems";
import { Checkbox, TextField } from "../../../forms/fields";
import { ListEditor } from "../../../forms/ListEditor";
import { RotationPanel } from "./rotationPanel";
import { newItemId, type EditorProps, type KindEditor } from "./types";

function RotationEditor({ definition, onChange, field }: EditorProps<RotationDefinition>) {
  return (
    <ListEditor<RotationItem>
      label="Items, in turn order"
      itemLabel="item"
      items={definition.items}
      getKey={(item) => item.id}
      createItem={() => ({ id: newItemId(), label: "", available: true })}
      onChange={(items) => onChange({ ...definition, items })}
      renderItem={(item, change) => (
        <>
          <TextField
            label="Label"
            value={item.label}
            onChange={(label) => change({ ...item, label })}
            {...field("items", item.id, "label")}
          />
          <Checkbox
            label="Available"
            checked={item.available}
            onChange={(available) => change({ ...item, available })}
            {...field("items", item.id, "available")}
          />
        </>
      )}
    />
  );
}

function summary({ items }: RotationDefinition): string {
  if (items.length === 0) {
    return "No items";
  }
  const count = items.length === 1 ? "1 item" : `${items.length} items`;
  const unavailable = items.filter((item) => !item.available).length;
  return unavailable === 0 ? count : `${count}, ${unavailable} unavailable`;
}

export const rotationEditor: KindEditor<RotationDefinition> = {
  label: "Rotation",
  emptyDefinition: () => ({ kind: "rotation", schema_version: 1, items: [] }),
  summary,
  Editor: RotationEditor,
  StatePanel: RotationPanel,
};
