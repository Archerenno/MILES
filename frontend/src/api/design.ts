import { apiWrite } from "./client";

export interface DesignQuestion {
  question: string;
  suggestions: string[];
}

export interface DesignAnswer {
  question: string;
  answer: string;
}

export interface DraftRequest {
  goal: string;
  answers: DesignAnswer[];
  /** With `change`, asks for a revision. */
  draft?: string;
  change?: string;
}

export function askDesignQuestions(goal: string): Promise<{ questions: DesignQuestion[] }> {
  return apiWrite("POST", "/design/questions", { goal });
}

/** `downgraded`: Haiku wrote it, because the budget is past the cap. */
export function draftDesign(request: DraftRequest): Promise<{ draft: string; downgraded: boolean }> {
  return apiWrite("POST", "/design/draft", request);
}

/** Writes exactly `text` to a new file. */
export function saveDesign(text: string): Promise<{ file_name: string }> {
  return apiWrite("POST", "/design/save", { text });
}
