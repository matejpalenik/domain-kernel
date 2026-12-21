"""Closed union of detached projection results."""

from domain_kernel.modeling.domain.interchange import JsonSchemaProjection, RdfProjection
from domain_kernel.modeling.domain.linkml import LinkmlProjection

type Projection = JsonSchemaProjection | RdfProjection | LinkmlProjection
