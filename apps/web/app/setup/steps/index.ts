// The wizard's steps in order. `group` is the settings group a step saves; `optional` steps can be skipped.

import type { GroupName } from "@/lib/types";

export type StepId = "admin" | GroupName | "done";

export type StepMeta = {
  id: StepId;
  /** Short name for the left rail. */
  name: string;
  km: string;
  /** The step's page heading. */
  title: string;
  description: string;
  optional?: boolean;
};

export const STEPS: StepMeta[] = [
  { id: "admin", name: "Admin account", km: "គណនីអ្នកគ្រប់គ្រង", title: "Create the admin account",
    description: "You will look after this space: invite your team, set budgets and connect services." },
  { id: "public_url", name: "Public address", km: "អាសយដ្ឋានសាធារណៈ", title: "Public address",
    description: "The rented training computers need a way to reach this app over the internet." },
  { id: "vast", name: "Vast.ai", km: "កុំព្យូទ័រជួល", title: "Vast.ai", optional: true,
    description: "Vast.ai rents out the powerful computers that do the training, by the hour. Needed before the first training; you can add it later." },
  { id: "llm", name: "AI provider", km: "អ្នកផ្តល់សេវា AI", title: "AI provider", optional: true,
    description: "An AI service helps turn your documents into practice examples for your model. You can add it later." },
  { id: "google", name: "Google Drive", km: "ហ្គូហ្គលដ្រាយ", title: "Google Drive", optional: true,
    description: "Lets people save finished models to their own Google Drive. You can do this later." },
  { id: "huggingface", name: "Hugging Face", km: "ហាកហ្គីងហ្វេស", title: "Hugging Face", optional: true,
    description: "Lets people publish finished models on Hugging Face. You can do this later." },
  { id: "defaults", name: "Team defaults", km: "លំនាំដើមរបស់ក្រុម", title: "Team defaults",
    description: "Spending limits that keep costs safe. Each person's budget can be changed later." },
  { id: "done", name: "Done", km: "រួចរាល់", title: "Done", description: "" },
];

/** Steps that save a settings group and are checked on reload to find where to resume. */
export const RESUMABLE: GroupName[] = ["public_url", "vast", "llm", "google", "huggingface"];
