import type { MetadataRoute } from "next";

import { siteUrl } from "@/shared/lib/site";

export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date();

  return [
    { url: `${siteUrl}/`, lastModified: now, changeFrequency: "daily", priority: 1 },
    { url: `${siteUrl}/leaders`, lastModified: now, changeFrequency: "hourly", priority: 0.7 },
    { url: `${siteUrl}/feed`, lastModified: now, changeFrequency: "hourly", priority: 0.7 },
  ];
}
