export const scenarios = [
  {
    title: "Chronological trigger extraction",
    tag: "Trigger extraction",
    color: "amber",
    text: "Locate a rare database connection timeout among repeated 503 responses.",
    query: "What caused the 503 errors for TENANT-X around 12:03?",
  },
  {
    title: "High-volume noise demultiplexing",
    tag: "Noise demux",
    color: "cyan",
    text: "Inspect TENANT-Z independently of the surrounding authentication traffic.",
    query:
      "Identify any system failures impacting TENANT-Z during the authentication volume spike.",
  },
  {
    title: "Unscoped incident triage",
    tag: "Tenant triage",
    color: "purple",
    text: "Compare rare error signals when the affected tenant is not yet known.",
    query:
      "We're seeing alerts across multiple tenants — which one needs investigation?",
  },
  {
    title: "Loudest-tenant red herring",
    tag: "Noise vs. fault",
    color: "green",
    text: "Check whether high-volume errors provide evidence of a system failure.",
    query:
      "TENANT-Y is throwing thousands of errors — what does the evidence show?",
  },
];
