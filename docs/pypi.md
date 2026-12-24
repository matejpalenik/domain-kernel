# Domain Kernel

Domain Kernel is an embeddable Python SDK for building, validating and sharing
business domain models. A model records the concepts, relationships and rules
that applications need to interpret business data consistently.

For example, a logistics company might promise a customer delivery by Friday
and record a warehouse receipt on Monday. Which event counts as delivery?
With Domain Kernel, an engineer can collect the sales and warehouse definitions,
review the source evidence with both teams and publish a versioned model.
Reporting applications can then use the same approved definition of a late shipment.

## Install

Use Python 3.13 or newer. This is an alpha release. The public API may change
and automated discovery is experimental.

```sh
python -m pip install domain-kernel==0.1.0a1
python -c "import domain_kernel"
```

The core includes SQLite. Install the `postgres` extra for PostgreSQL.
Document processing and model inference are optional.

The [quickstart](https://github.com/prague-engineering/domain-kernel#quickstart)
walks through a shipment example. See the
[configuration recipes](https://github.com/prague-engineering/domain-kernel/tree/main/examples/config)
and [interactive notebook](https://github.com/prague-engineering/domain-kernel/tree/main/examples/notebooks)
for a working setup.
