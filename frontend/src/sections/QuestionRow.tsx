import type { Choice, Question } from "../api/questions";
import { formatTime } from "./formatTime";

/** A choice as it is shown wherever it can be typed: the number is its position. */
export const choiceText = (choice: Choice) => `[${choice.number}] ${choice.label}`;

export function ChoiceLines({ choices }: { choices: readonly Choice[] }) {
  return (
    <ul className="question-choices">
      {choices.map((choice) => (
        <li key={choice.number}>{choiceText(choice)}</li>
      ))}
    </ul>
  );
}

function outcome(question: Question): string {
  const choice = question.matched_choice;
  const answer = choice ? choiceText(choice) : (question.answer_value ?? "");
  if (question.answered_by === "default") {
    return `Timed out, so the default was used: ${answer}`;
  }
  // On a choice question, no matched choice means the owner picked "Other".
  const ownWords = question.choices !== null && !choice;
  return `${ownWords ? "Your own answer" : "Your answer"}: ${answer}`;
}

export default function QuestionRow({ question }: { question: Question }) {
  const waiting = question.status === "pending";

  return (
    <li className="message question">
      <p className="message-meta">
        <span>miles</span>
        <time dateTime={question.created_at}>{formatTime(question.created_at)}</time>
        {waiting && <span className="question-waiting">waiting for your answer</span>}
      </p>
      <p className="message-text">{question.prompt}</p>
      {waiting && question.choices && <ChoiceLines choices={question.choices} />}
      {!waiting && <p className="question-outcome">{outcome(question)}</p>}
    </li>
  );
}
