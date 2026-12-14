export class InvalidAmountError extends Error {}

export class InsufficientCapacityError extends Error {}

export class InsufficientReservationError extends Error {}

export class CapacityPool {
  #reserved: number = 0;

  private constructor() {}

  public static create(): CapacityPool {
    return new CapacityPool();
  }

  public get reserved(): number {
    return this.#reserved;
  }

  public reserve(amount: number): void {
    this.#validateAmount(amount);
    if (this.#reserved + amount > 100) {
      throw new InsufficientCapacityError();
    }
    this.#reserved += amount;
  }

  public release(amount: number): void {
    this.#validateAmount(amount);
    if (amount > this.#reserved) {
      throw new InsufficientReservationError();
    }
    this.#reserved -= amount;
  }

  #validateAmount(amount: number): void {
    if (!Number.isSafeInteger(amount) || amount <= 0) {
      throw new InvalidAmountError();
    }
  }
}
