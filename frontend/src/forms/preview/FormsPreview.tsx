import { type CSSProperties, type ReactNode, useState } from "react";

import { Button } from "../Button";
import { Checkbox, DateField, NumberField, SelectField, TextArea, TextField } from "../fields";
import { FormError } from "../FormError";
import { ListEditor } from "../ListEditor";

// Invented text only: the screenshots of this page are public.

const columns: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(min(18rem, 100%), 1fr))",
  gap: "var(--space-3)",
  alignItems: "start",
};

const buttonRow: CSSProperties = { display: "flex", flexWrap: "wrap", gap: "var(--space-2)" };

const rooms = [
  { value: "kitchen", label: "Kitchen" },
  { value: "hallway", label: "Hallway" },
  { value: "garden-shed", label: "Garden shed" },
];

interface Step {
  id: string;
  name: string;
  room: string;
  minutes: number | null;
}

interface Area {
  id: string;
  name: string;
  jobs: { id: string; name: string }[];
}

const newId = () => crypto.randomUUID();

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card">
      <h1>{title}</h1>
      {children}
    </section>
  );
}

function FieldStates() {
  const [text, setText] = useState("");
  const [filledText, setFilledText] = useState("Sample household");
  const [wrongText, setWrongText] = useState("Sample household");
  const [notes, setNotes] = useState("");
  const [filledNotes, setFilledNotes] = useState("Water the plants.\nSweep the hallway.");
  const [wrongNotes, setWrongNotes] = useState("Sweep");
  const [number, setNumber] = useState<number | null>(null);
  const [filledNumber, setFilledNumber] = useState<number | null>(25);
  const [wrongNumber, setWrongNumber] = useState<number | null>(-5);
  const [date, setDate] = useState("");
  const [filledDate, setFilledDate] = useState("2030-04-01");
  const [wrongDate, setWrongDate] = useState("2030-01-15");
  const [noRoom, setNoRoom] = useState("");
  const [room, setRoom] = useState("kitchen");
  const [wrongRoom, setWrongRoom] = useState("hallway");
  const [off, setOff] = useState(false);
  const [on, setOn] = useState(true);
  const [wrong, setWrong] = useState(false);
  const ignore = () => {};

  return (
    <>
      <Section title="Text field">
        <div style={columns}>
          <TextField label="Empty" placeholder="Sample name" value={text} onChange={setText} />
          <div id="text-field">
            <TextField label="Filled" value={filledText} onChange={setFilledText} />
          </div>
          <div id="text-field-error">
            <TextField
              label="With an error"
              error="Another household already has this name."
              value={wrongText}
              onChange={setWrongText}
            />
          </div>
          <TextField label="Disabled" disabled value="Sample household" onChange={ignore} />
        </div>
      </Section>

      <Section title="Text area">
        <div style={columns}>
          <TextArea label="Empty" placeholder="Sample notes" value={notes} onChange={setNotes} />
          <TextArea label="Filled" value={filledNotes} onChange={setFilledNotes} />
          <TextArea
            label="With an error"
            error="Write at least one full sentence, so that the job is clear to whoever does it next."
            value={wrongNotes}
            onChange={setWrongNotes}
          />
          <TextArea label="Disabled" disabled value="Water the plants." onChange={ignore} />
        </div>
      </Section>

      <Section title="Number field">
        <div style={columns}>
          <NumberField label="Empty" value={number} onChange={setNumber} />
          <NumberField label="Filled" value={filledNumber} onChange={setFilledNumber} />
          <NumberField
            label="With an error"
            error="Must be 1 or more."
            value={wrongNumber}
            onChange={setWrongNumber}
          />
          <NumberField label="Disabled" disabled value={25} onChange={ignore} />
        </div>
      </Section>

      <Section title="Date field">
        <div style={columns}>
          <DateField label="Empty" value={date} onChange={setDate} />
          <div id="date-field">
            <DateField label="Filled" value={filledDate} onChange={setFilledDate} />
          </div>
          <div id="date-field-error">
            <DateField
              label="With an error"
              error="Pick a date after 1 April."
              value={wrongDate}
              onChange={setWrongDate}
            />
          </div>
          <DateField label="Disabled" disabled value="2030-04-01" onChange={ignore} />
        </div>
      </Section>

      <Section title="Select">
        <div style={columns}>
          <SelectField
            label="Empty"
            options={[{ value: "", label: "Choose a room" }, ...rooms]}
            value={noRoom}
            onChange={setNoRoom}
          />
          <SelectField label="Filled" options={rooms} value={room} onChange={setRoom} />
          <SelectField
            label="With an error"
            error="This room is already used."
            options={rooms}
            value={wrongRoom}
            onChange={setWrongRoom}
          />
          <SelectField
            label="Disabled"
            disabled
            options={rooms}
            value="garden-shed"
            onChange={ignore}
          />
        </div>
      </Section>

      <Section title="Checkbox">
        <div style={columns}>
          <Checkbox label="Off" checked={off} onChange={setOff} />
          <Checkbox label="On" checked={on} onChange={setOn} />
          <Checkbox
            label="With an error"
            error="Tick this before you save."
            checked={wrong}
            onChange={setWrong}
          />
          <Checkbox label="Disabled, off" disabled checked={false} onChange={ignore} />
          <Checkbox label="Disabled, on" disabled checked onChange={ignore} />
        </div>
      </Section>
    </>
  );
}

function Lists() {
  const [steps, setSteps] = useState<Step[]>([
    { id: "step-1", name: "Sweep the floor", room: "kitchen", minutes: 15 },
    { id: "step-2", name: "Dust the shelves", room: "hallway", minutes: 10 },
    { id: "step-3", name: "Sort the tools", room: "garden-shed", minutes: 25 },
  ]);
  const [empty, setEmpty] = useState<Step[]>([]);
  const [areas, setAreas] = useState<Area[]>([
    {
      id: "area-1",
      name: "Ground floor",
      jobs: [
        { id: "job-1", name: "Kitchen" },
        { id: "job-2", name: "Hallway" },
      ],
    },
    { id: "area-2", name: "Outside", jobs: [{ id: "job-3", name: "Garden shed" }] },
  ]);

  const stepList = {
    itemLabel: "step",
    getKey: (step: Step) => step.id,
    createItem: (): Step => ({ id: newId(), name: "", room: "kitchen", minutes: null }),
    renderItem: (step: Step, onStepChange: (step: Step) => void) => (
      <>
        <TextField
          label="Name"
          value={step.name}
          onChange={(name) => onStepChange({ ...step, name })}
        />
        <SelectField
          label="Room"
          options={rooms}
          value={step.room}
          onChange={(room) => onStepChange({ ...step, room })}
        />
        <NumberField
          label="Minutes"
          min={1}
          value={step.minutes}
          onChange={(minutes) => onStepChange({ ...step, minutes })}
        />
      </>
    ),
  };

  return (
    <>
      <Section title="List">
        <ListEditor label="Steps" items={steps} onChange={setSteps} {...stepList} />
      </Section>

      <Section title="Empty list">
        <ListEditor label="Steps" items={empty} onChange={setEmpty} {...stepList} />
      </Section>

      <Section title="Nested list">
        <ListEditor
          label="Areas"
          itemLabel="area"
          items={areas}
          getKey={(area) => area.id}
          createItem={() => ({ id: newId(), name: "", jobs: [] })}
          onChange={setAreas}
          renderItem={(area, onAreaChange) => (
            <>
              <TextField
                label="Area name"
                value={area.name}
                onChange={(name) => onAreaChange({ ...area, name })}
              />
              <ListEditor
                label="Jobs"
                itemLabel="job"
                items={area.jobs}
                getKey={(job) => job.id}
                createItem={() => ({ id: newId(), name: "" })}
                onChange={(jobs) => onAreaChange({ ...area, jobs })}
                renderItem={(job, onJobChange) => (
                  <TextField
                    label="Job name"
                    value={job.name}
                    onChange={(name) => onJobChange({ ...job, name })}
                  />
                )}
              />
            </>
          )}
        />
      </Section>
    </>
  );
}

/** Every form part in every state, for screenshots and for reworking the look. Dev only. */
export function FormsPreview() {
  return (
    // The shell has no bottom padding, because in the app the command dock is there.
    <main className="shell" style={{ paddingBottom: "var(--space-3)" }}>
      <FieldStates />

      <Section title="Form error">
        <FormError messages={["The household couldn't be saved. Try again."]} />
        <FormError
          messages={[
            "The household needs a name.",
            "Kitchen is listed twice.",
            "Hallway has no jobs.",
          ]}
        />
      </Section>

      <Section title="Buttons">
        <div style={buttonRow}>
          <span id="button-main">
            <Button variant="main">Save changes</Button>
          </span>
          <Button>Cancel</Button>
          <Button disabled>Not available</Button>
        </div>
        <div style={buttonRow}>
          <Button variant="main" size="small">
            Save changes
          </Button>
          <Button size="small">Cancel</Button>
        </div>
      </Section>

      <Lists />
    </main>
  );
}
