import * as fc from "fast-check";
import { describe, expect, it } from "vitest";

import {
  CapacityPool,
  InsufficientCapacityError,
  InsufficientReservationError,
  InvalidAmountError,
} from "./capacity-pool.js";

type PoolModel = { reserved: number };

class ReserveCommand implements fc.Command<PoolModel, CapacityPool> {
  readonly #amount: number;

  public constructor(amount: number) {
    this.#amount = amount;
  }

  public check(model: Readonly<PoolModel>): boolean {
    return model.reserved + this.#amount <= 100;
  }

  public run(model: PoolModel, pool: CapacityPool): void {
    pool.reserve(this.#amount);
    model.reserved += this.#amount;
    expect(pool.reserved).toBe(model.reserved);
  }

  public toString(): string {
    return `Reserve(${this.#amount})`;
  }
}

class ReleaseCommand implements fc.Command<PoolModel, CapacityPool> {
  readonly #amount: number;

  public constructor(amount: number) {
    this.#amount = amount;
  }

  public check(model: Readonly<PoolModel>): boolean {
    return this.#amount <= model.reserved;
  }

  public run(model: PoolModel, pool: CapacityPool): void {
    pool.release(this.#amount);
    model.reserved -= this.#amount;
    expect(pool.reserved).toBe(model.reserved);
  }

  public toString(): string {
    return `Release(${this.#amount})`;
  }
}

describe("CapacityPool", () => {
  it("increases reserved units by an accepted amount", () => {
    fc.assert(
      fc.property(fc.integer({ min: 1, max: 100 }), (amount) => {
        const pool = CapacityPool.create();

        pool.reserve(amount);

        expect(pool.reserved).toBe(amount);
      }),
    );
  });

  it("preserves reserved units when capacity is exceeded", () => {
    const inputs = fc.integer({ min: 1, max: 100 }).chain((initial) =>
      fc.integer({ min: 101 - initial, max: 100 }).map((amount) => ({
        initial,
        amount,
      })),
    );
    fc.assert(
      fc.property(inputs, ({ initial, amount }) => {
        const pool = CapacityPool.create();
        pool.reserve(initial);

        expect(() => pool.reserve(amount)).toThrow(InsufficientCapacityError);

        expect(pool.reserved).toBe(initial);
      }),
    );
  });

  it("preserves reserved units when a release exceeds the reservation", () => {
    const inputs = fc.integer({ min: 1, max: 99 }).chain((initial) =>
      fc.integer({ min: initial + 1, max: 100 }).map((amount) => ({
        initial,
        amount,
      })),
    );
    fc.assert(
      fc.property(inputs, ({ initial, amount }) => {
        const pool = CapacityPool.create();
        pool.reserve(initial);

        expect(() => pool.release(amount)).toThrow(InsufficientReservationError);

        expect(pool.reserved).toBe(initial);
      }),
    );
  });

  it("rejects release from an empty pool", () => {
    const pool = CapacityPool.create();

    expect(() => pool.release(1)).toThrow(InsufficientReservationError);

    expect(pool.reserved).toBe(0);
  });

  it.each([0, -1, 0.5, Number.NaN])("rejects invalid amount %s", (amount) => {
    const pool = CapacityPool.create();

    expect(() => pool.reserve(amount)).toThrow(InvalidAmountError);

    expect(pool.reserved).toBe(0);
  });

  it("preserves the independent balance across accepted command histories", () => {
    const commands: fc.Arbitrary<fc.Command<PoolModel, CapacityPool>>[] = [
      fc.integer({ min: 1, max: 100 }).map((amount) => new ReserveCommand(amount)),
      fc.integer({ min: 1, max: 100 }).map((amount) => new ReleaseCommand(amount)),
    ];
    fc.assert(
      fc.property(fc.commands(commands, { maxCommands: 20 }), (history) => {
        fc.modelRun(
          () => ({ model: { reserved: 0 }, real: CapacityPool.create() }),
          history,
        );
      }),
    );
  });
});
