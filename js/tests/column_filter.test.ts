/******************************************************************************
 *
 * Copyright (c) 2019, the jupyter-fs authors.
 *
 * This file is part of the jupyter-fs library, distributed under the terms of
 * the Apache License 2.0.  The full license can be found in the LICENSE file.
 *
 */
import { FilterPatterns } from "@tree-finder/base";

import {
  matchLastModifiedFilter,
  matchSizeFilter,
  parseComparisonPattern,
  parseFilterDate,
  parseSizeToBytes,
  patchContentsModelFiltering,
} from "../src/column_filter";
import { ContentsProxy } from "../src/contents_proxy";

describe("parseComparisonPattern", () => {
  it("parses comparison operators", () => {
    expect(parseComparisonPattern(">= 10")).toEqual({ op: ">=", rest: "10" });
    expect(parseComparisonPattern("<1 MiB")).toEqual({ op: "<", rest: "1 MiB" });
    expect(parseComparisonPattern("days")).toEqual({ op: null, rest: "days" });
  });
});

describe("parseSizeToBytes", () => {
  it("parses byte magnitudes with units", () => {
    expect(parseSizeToBytes("1024")).toBe(1024);
    expect(parseSizeToBytes("1 KiB")).toBe(1024);
    expect(parseSizeToBytes("2 MB")).toBe(2_000_000);
  });

  it("rejects negative byte magnitudes", () => {
    expect(parseSizeToBytes("-500 B")).toBe(null);
    expect(parseSizeToBytes("-1 KiB")).toBe(null);
  });
});

describe("matchSizeFilter", () => {
  it("matches human-readable substrings", () => {
    expect(matchSizeFilter(1536, "KiB")).toBe(true);
    expect(matchSizeFilter(1536, "1.5")).toBe(true);
  });

  it("supports ordered comparisons on raw bytes", () => {
    expect(matchSizeFilter(2048, ">1 KiB")).toBe(true);
    expect(matchSizeFilter(512, ">1 KiB")).toBe(false);
    expect(matchSizeFilter(1000, "<=1 KB")).toBe(true);
  });

  it("does not treat negative comparison targets as byte filters", () => {
    expect(matchSizeFilter(0, "> -500 B")).toBe(false);
  });

  it("rejects missing sizes unless pattern is empty", () => {
    expect(matchSizeFilter(null, "1")).toBe(false);
    expect(matchSizeFilter(undefined, "")).toBe(true);
  });
});

describe("matchLastModifiedFilter", () => {
  const iso = "2020-06-15T12:00:00.000Z";

  it("matches relative-time display text", () => {
    expect(matchLastModifiedFilter(iso, "year")).toBe(true);
  });

  it("supports ordered comparisons on parsed dates", () => {
    expect(matchLastModifiedFilter(iso, ">2019-01-01")).toBe(true);
    expect(matchLastModifiedFilter(iso, "<2019-01-01")).toBe(false);
  });
});

describe("parseFilterDate", () => {
  it("parses ISO date strings", () => {
    const date = parseFilterDate("2024-05-01");
    expect(date?.getUTCFullYear()).toBe(2024);
  });
});

describe("patchContentsModelFiltering", () => {
  it("ignores expand when the row index is out of bounds", async () => {
    const requestDraw = jest.fn();
    const rootExpand = jest.fn().mockResolvedValue(undefined);
    const model = {
      pathDepth: 0,
      requestDraw,
      _contents: [] as [],
      _filterPatterns: new FilterPatterns<ContentsProxy.IJupyterContentRow>(),
      _parentMap: new WeakMap<
        ContentsProxy.IJupyterContentRow,
        ContentsProxy.IJupyterContentRow
      >(),
      _root: { expand: rootExpand },
      _sortStates: {} as import("@tree-finder/base").SortStates<ContentsProxy.IJupyterContentRow>,
    } as unknown as Parameters<typeof patchContentsModelFiltering>[0];

    patchContentsModelFiltering(model);

    await expect(model.expand(0)).resolves.toBeUndefined();
    expect(requestDraw).not.toHaveBeenCalled();
  });
});
