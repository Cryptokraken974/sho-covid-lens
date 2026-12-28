import type { NextConfig } from "next";
const config: NextConfig = {
  devIndicators: false,
  webpack(settings, { isServer, dev }) {
    // Keep each dataset chunk below 2 MiB.
    if (!isServer && !dev) {
      const groups = settings.optimization.splitChunks.cacheGroups;
      groups["dcci-data"] = {
        test: (module: { resource?: string }) =>
          module.resource?.replaceAll("\\", "/").includes("/data/dcci/score") ?? false,
        name: "dcci-data",
        chunks: "all",
        priority: 55,
        enforce: true,
      };
      for (const file of ["czech", "external"]) {
        groups["older-" + file] = {
          test: (module: { resource?: string }) =>
            module.resource?.replaceAll("\\", "/").endsWith("/data/older/" + file + ".json") ?? false,
          name: "older-" + file,
          chunks: "all",
          priority: 55,
          enforce: true,
        };
      }
      for (const file of ["daily", "weekly", "trials"]) {
        groups["dayzero-" + file] = {
          test: (module: { resource?: string }) =>
            module.resource?.replaceAll("\\", "/").endsWith("/data/dayzero/" + file + ".json") ?? false,
          name: "dayzero-" + file,
          chunks: "all",
          priority: 55,
          enforce: true,
        };
      }
    }
    return settings;
  },
  poweredByHeader: false,
  turbopack: { root: process.cwd() },
};
export default config;
