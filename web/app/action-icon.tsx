const paths = {
  check: "m4 12 5 5L20 6",
  photo: "M3 4h18v16H3z M3 16l5-6 4 4 3-3 6 6",
  file: "M5 2h9l5 5v15H5z M14 2v6h5",
  eye: "M2 12s3.7-7 10-7 10 7 10 7-3.7 7-10 7S2 12 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0",
  next: "m9 5 7 7-7 7", arrow: "M4 12h16m-6-6 6 6-6 6",
  plus: "M12 5v14M5 12h14", external: "M7 17 17 7M7 7h10v10",
  swap: "M3 8h17m-5-5 5 5-5 5 M21 16H4m5-5-5 5 5 5",
  close: "m5 5 14 14 M19 5 5 19",
};

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg className="inspection-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth={name === "check" ? 3 : 1.75} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>;
}
