"""Order queries and mutations."""

from shopify_gql_cli.core.client import ShopifyAPIError, ShopifyClient

LIST_ORDERS_QUERY = """
query($first: Int!, $after: String, $query: String) {
  orders(first: $first, after: $after, query: $query) {
    edges {
      node {
        id
        name
        createdAt
        displayFinancialStatus
        displayFulfillmentStatus
        totalPriceSet { shopMoney { amount currencyCode } }
        customer { displayName email }
        lineItems(first: 5) {
          edges {
            node {
              title
              quantity
              originalUnitPriceSet { shopMoney { amount currencyCode } }
            }
          }
        }
      }
      cursor
    }
    pageInfo { hasNextPage endCursor }
  }
}
"""

GET_ORDER_QUERY = """
query($id: ID!) {
  order(id: $id) {
    id
    name
    createdAt
    closedAt
    cancelledAt
    displayFinancialStatus
    displayFulfillmentStatus
    note
    tags
    totalPriceSet { shopMoney { amount currencyCode } }
    subtotalPriceSet { shopMoney { amount currencyCode } }
    totalTaxSet { shopMoney { amount currencyCode } }
    totalShippingPriceSet { shopMoney { amount currencyCode } }
    customer { id displayName email phone }
    shippingAddress {
      address1
      address2
      city
      country
      zip
    }
    lineItems(first: 50) {
      edges {
        node {
          id
          title
          sku
          quantity
          originalUnitPriceSet { shopMoney { amount currencyCode } }
          variant { id title }
        }
      }
    }
    fulfillments {
      id
      status
      trackingInfo { number url company }
    }
  }
}
"""

CANCEL_ORDER_MUTATION = """
mutation($orderId: ID!, $reason: OrderCancelReason!, $notifyCustomer: Boolean, $refundMethod: OrderCancelRefundMethodInput, $restock: Boolean!, $staffNote: String) {
  orderCancel(
    orderId: $orderId
    reason: $reason
    notifyCustomer: $notifyCustomer
    refundMethod: $refundMethod
    restock: $restock
    staffNote: $staffNote
  ) {
    job { id }
    orderCancelUserErrors { field message code }
  }
}
"""

CLOSE_ORDER_MUTATION = """
mutation($input: OrderCloseInput!) {
  orderClose(input: $input) {
    order { id name }
    userErrors { field message }
  }
}
"""


def _ensure_gid(raw_id: str, resource: str = "Order") -> str:
    """Convert a plain numeric ID to a Shopify GID if needed."""
    if raw_id.startswith("gid://"):
        return raw_id
    return f"gid://shopify/{resource}/{raw_id}"


def _has_filter(query: str, key: str) -> bool:
    """Check whether *query* already contains a ``key:`` filter."""
    return query.startswith(f"{key}:") or f" {key}:" in query


def list_orders(
    client: ShopifyClient,
    first: int = 10,
    after: str | None = None,
    query: str | None = None,
) -> dict:
    """Query orders with optional search string.

    Defaults to ``status:any`` (all orders).  Pass an explicit ``status:``
    filter to restrict results (e.g. ``status:open``).
    """
    if not query:
        effective_query = "status:any"
    elif _has_filter(query, "status"):
        effective_query = query
    else:
        effective_query = f"status:any {query}"
    result = client.execute(
        LIST_ORDERS_QUERY, {"first": first, "after": after, "query": effective_query}
    )
    return result["data"]["orders"]


def get_order(client: ShopifyClient, order_id: str) -> dict:
    """Get a single order by ID (accepts plain numeric or full GID)."""
    gid = _ensure_gid(order_id, "Order")
    result = client.execute(GET_ORDER_QUERY, {"id": gid})
    return result["data"]["order"]


def cancel_order(
    client: ShopifyClient,
    order_id: str,
    reason: str,
    notify_customer: bool = False,
    refund: bool = True,
    restock: bool = True,
    staff_note: str | None = None,
) -> dict:
    """Cancel an order, refunding to the original payment methods when refund is set."""
    gid = _ensure_gid(order_id, "Order")
    variables: dict = {
        "orderId": gid,
        "reason": reason,
        "notifyCustomer": notify_customer,
        "restock": restock,
    }
    if refund:
        variables["refundMethod"] = {"originalPaymentMethodsRefund": True}
    if staff_note:
        variables["staffNote"] = staff_note
    result = client.execute(CANCEL_ORDER_MUTATION, variables)
    payload = result["data"]["orderCancel"]
    if payload["orderCancelUserErrors"]:
        errors = "; ".join(e["message"] for e in payload["orderCancelUserErrors"])
        raise ShopifyAPIError(f"Order cancel failed: {errors}")
    return payload


def close_order(client: ShopifyClient, order_id: str) -> dict:
    """Close an order."""
    gid = _ensure_gid(order_id, "Order")
    result = client.execute(CLOSE_ORDER_MUTATION, {"input": {"id": gid}})
    return result["data"]["orderClose"]
