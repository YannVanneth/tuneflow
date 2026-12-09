// A translated sentence with some words styled, e.g. "We'll create about {n} examples" with {n} in bold.
// The whole template goes through t() so Khmer can move the pieces around.

import { Fragment } from "react";

export function Rich({ text, parts }: { text: string; parts: Record<string, React.ReactNode> }) {
  const bits = text.split(/(\{\w+\})/g);
  return (
    <>
      {bits.map((b, i) => {
        const key = /^\{(\w+)\}$/.exec(b)?.[1];
        return <Fragment key={i}>{key && key in parts ? parts[key] : b}</Fragment>;
      })}
    </>
  );
}
