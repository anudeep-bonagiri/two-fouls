// Chair six: the first folding chair past the assistant coaches. Two rivets on the backrest are its eyes.
export type Pose = "sit" | "play" | "close" | "shut";

const LABEL: Record<Pose, string> = {
  sit: "Chair six, open, with a towel over its back",
  play: "Chair six, folded flat and leaning on the scorer's table",
  close: "Chair six, half open and tipped on two legs",
  shut: "Chair six, folded shut",
};

function Open({ towel, seat }: { towel: boolean; seat: number }) {
  return (
    <>
      <rect x={16} y={7} width={30} height={15} rx={4} />
      <circle cx={25} cy={14.5} r={1.9} fill="currentColor" stroke="none" />
      <circle cx={36} cy={14.5} r={1.9} fill="currentColor" stroke="none" />
      <path d="M18 22 L16 36 M44 22 L46 36" />
      <rect x={11} y={36} width={40} height={seat} rx={3.5} />
      <path d={`M14 ${36 + seat} L10 60 M48 ${36 + seat} L52 60 M12.6 54 H49.4`} />
      {towel && <path d="M40 4.5 H51 V25 q-2.75 2.4 -5.5 0 t-5.5 0 Z" fill="var(--paper)" />}
    </>
  );
}

function Flat() {
  return (
    <>
      <path d="M14 10 V60 M50 10 V60 M14 53 H50" />
      <rect x={14} y={6} width={36} height={15} rx={4} fill="var(--paper)" />
      <circle cx={26} cy={13.5} r={1.9} fill="currentColor" stroke="none" />
      <circle cx={38} cy={13.5} r={1.9} fill="currentColor" stroke="none" />
      <rect x={18} y={25} width={28} height={21} rx={3} />
    </>
  );
}

export default function Chair({ pose, size = 64, className = "chair" }: { pose: Pose; size?: number; className?: string }) {
  return (
    <svg className={className} viewBox="0 0 64 64" width={size} height={size} role="img" aria-label={LABEL[pose]} fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="round" strokeLinejoin="round">
      {pose === "sit" && <Open towel seat={8} />}
      {pose === "shut" && <Flat />}
      {pose === "close" && (
        <>
          <g transform="rotate(11 52 60)"><Open towel={false} seat={13} /></g>
          <path d="M4 61.5 H60" strokeWidth={1.2} />
        </>
      )}
      {pose === "play" && (
        <>
          <g transform="translate(-13 1) rotate(13 50 60)"><Flat /></g>
          <path d="M47 17 H63 M57 17 V61" />
        </>
      )}
    </svg>
  );
}
