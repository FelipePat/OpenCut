export function pageHead(page: string, description: string) {
  return {
    meta: [
      { title: `${page} — OpenCut Desktop` },
      { name: "description", content: description },
      { property: "og:title", content: `${page} — OpenCut Desktop` },
      { property: "og:description", content: description },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  };
}
