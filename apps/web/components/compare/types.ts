export type CompareVote = "before" | "after" | "same";

export type CompareRow = {
  idx: number;
  question: string;
  before: string;
  after: string;
  vote: CompareVote | null;
};

export type CompareSummary = {
  total: number;
  voted: number;
  after: number;
  before: number;
  same: number;
};

export type CompareResponse = {
  run_id: string;
  run_name: string;
  can_vote: boolean;
  rows: CompareRow[];
  summary: CompareSummary;
};

export type VoteResponse = {
  idx: number;
  vote: CompareVote | null;
  summary: CompareSummary;
};
