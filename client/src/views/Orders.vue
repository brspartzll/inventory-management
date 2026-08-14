<template>
  <div class="orders">
    <div class="page-header">
      <h2>{{ t('orders.title') }}</h2>
      <p>{{ t('orders.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="stats-grid">
        <div class="stat-card success">
          <div class="stat-label">{{ t('status.delivered') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Delivered').length }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('status.shipped') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Shipped').length }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('status.processing') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Processing').length }}</div>
        </div>
        <div class="stat-card danger">
          <div class="stat-label">{{ t('status.backordered') }}</div>
          <div class="stat-value">{{ getOrdersByStatus('Backordered').length }}</div>
        </div>
      </div>

      <div class="card submitted-orders-card">
        <div class="card-header">
          <h3 class="card-title">{{ t('orders.submittedOrders') }} ({{ submittedOrders.length }})</h3>
        </div>
        <p class="card-description">{{ t('orders.submittedDescription') }}</p>

        <div v-if="!submittedOrders.length" class="empty-state">
          {{ t('orders.noSubmittedOrders') }}
        </div>

        <div v-else class="submitted-list">
          <div v-for="order in submittedOrders" :key="order.id" class="submitted-order">
            <div class="submitted-order-top">
              <div class="submitted-order-id">
                <strong>{{ order.order_number }}</strong>
                <span :class="['badge', getOrderStatusClass(order.status)]">
                  {{ t(`status.${order.status.toLowerCase()}`) }}
                </span>
              </div>
              <div class="submitted-order-value">{{ currencySymbol }}{{ order.total_value.toLocaleString() }}</div>
            </div>

            <div class="submitted-order-meta">
              <span class="meta-item">{{ t('orders.submittedOn') }}: {{ formatDate(order.order_date) }}</span>
              <span class="meta-item">{{ t('orders.itemsCount', { count: order.items.length }) }}</span>
              <span class="meta-item">{{ t('orders.leadTime') }}: {{ formatLeadTime(order) }}</span>
              <span :class="['badge', getArrivalInfo(order).className]">
                {{ t('orders.arrives', { date: formatDate(order.expected_delivery) }) }} &middot; {{ getArrivalInfo(order).text }}
              </span>
            </div>

            <details class="items-details submitted-items-details">
              <summary class="items-summary">{{ t('orders.table.items') }}</summary>
              <div class="submitted-items-dropdown">
                <table class="submitted-items-table">
                  <thead>
                    <tr>
                      <th>{{ t('inventory.table.sku') }}</th>
                      <th>{{ t('inventory.table.itemName') }}</th>
                      <th>{{ t('orders.quantity') }}</th>
                      <th>{{ t('orders.leadTime') }}</th>
                      <th>{{ t('orders.table.expectedDelivery') }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="item in order.items" :key="item.sku">
                      <td>{{ item.sku }}</td>
                      <td>{{ translateProductName(item.name) }}</td>
                      <td>{{ item.quantity }}</td>
                      <td>{{ t('restocking.days', { count: item.lead_time_days }) }}</td>
                      <td>{{ formatDate(item.expected_arrival) }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </details>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('orders.allOrders') }} ({{ orders.length }})</h3>
        </div>
        <div class="table-container">
          <table class="orders-table">
            <thead>
              <tr>
                <th class="col-order-number">{{ t('orders.table.orderNumber') }}</th>
                <th class="col-customer">{{ t('orders.table.customer') }}</th>
                <th class="col-items">{{ t('orders.table.items') }}</th>
                <th class="col-status">{{ t('orders.table.status') }}</th>
                <th class="col-date">{{ t('orders.table.orderDate') }}</th>
                <th class="col-date">{{ t('orders.table.expectedDelivery') }}</th>
                <th class="col-value">{{ t('orders.table.totalValue') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="order in orders" :key="order.id">
                <td class="col-order-number"><strong>{{ order.order_number }}</strong></td>
                <td class="col-customer">{{ translateCustomerName(order.customer) }}</td>
                <td class="col-items">
                  <details class="items-details">
                    <summary class="items-summary">
                      {{ t('orders.itemsCount', { count: order.items.length }) }}
                    </summary>
                    <div class="items-dropdown">
                      <div v-for="(item, idx) in order.items" :key="idx" class="item-entry">
                        <span class="item-name">{{ translateProductName(item.name) }}</span>
                        <span class="item-meta">{{ t('orders.quantity') }}: {{ item.quantity }} @ {{ currencySymbol }}{{ item.unit_price }}</span>
                      </div>
                    </div>
                  </details>
                </td>
                <td class="col-status">
                  <span :class="['badge', getOrderStatusClass(order.status)]">
                    {{ t(`status.${order.status.toLowerCase()}`) }}
                  </span>
                </td>
                <td class="col-date">{{ formatDate(order.order_date) }}</td>
                <td class="col-date">{{ formatDate(order.expected_delivery) }}</td>
                <td class="col-value"><strong>{{ currencySymbol }}{{ order.total_value.toLocaleString() }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, onMounted, watch, computed } from 'vue'
import { api } from '../api'
import { useFilters } from '../composables/useFilters'
import { useI18n } from '../composables/useI18n'

export default {
  name: 'Orders',
  setup() {
    const { t, currentCurrency, translateProductName, translateCustomerName } = useI18n()

    const currencySymbol = computed(() => {
      return currentCurrency.value === 'JPY' ? '¥' : '$'
    })
    const loading = ref(true)
    const error = ref(null)
    const orders = ref([])

    // Use shared filters
    const {
      selectedPeriod,
      selectedLocation,
      selectedCategory,
      selectedStatus,
      getCurrentFilters
    } = useFilters()

    const loadOrders = async () => {
      try {
        loading.value = true
        const filters = getCurrentFilters()
        const fetchedOrders = await api.getOrders(filters)

        // Sort orders by order_date (earliest first)
        orders.value = fetchedOrders.sort((a, b) => {
          const dateA = new Date(a.order_date)
          const dateB = new Date(b.order_date)
          return dateA - dateB
        })
      } catch (err) {
        error.value = 'Failed to load orders: ' + err.message
      } finally {
        loading.value = false
      }
    }

    // Watch for filter changes and reload data
    watch([selectedPeriod, selectedLocation, selectedCategory, selectedStatus], () => {
      loadOrders()
    })

    const getOrdersByStatus = (status) => {
      return orders.value.filter(order => order.status === status)
    }

    // Restocking orders submitted from the Restocking tab, newest first. They live in
    // the same list "All Orders" renders (tagged order_type: 'restock'), so this is a
    // filtered view on top, not a separate fetch.
    const submittedOrders = computed(() => {
      return orders.value
        .filter(order => order.order_type === 'restock')
        .sort((a, b) => new Date(b.order_date) - new Date(a.order_date))
    })

    const getLeadTimeRange = (order) => {
      const days = (order.items || [])
        .map(item => item.lead_time_days)
        .filter(value => typeof value === 'number' && !isNaN(value))
      if (!days.length) return { min: 0, max: 0 }
      return { min: Math.min(...days), max: Math.max(...days) }
    }

    const formatLeadTime = (order) => {
      const { min, max } = getLeadTimeRange(order)
      return min === max
        ? t('restocking.days', { count: min })
        : t('orders.leadTimeRange', { min, max })
    }

    // Arrival status relative to "today", compared at day granularity so an order
    // due earlier today doesn't read as overdue.
    const getArrivalInfo = (order) => {
      const expected = new Date(order.expected_delivery)
      if (isNaN(expected.getTime())) {
        return { text: '', className: 'info' }
      }

      const startOfDay = (date) => new Date(date.getFullYear(), date.getMonth(), date.getDate())
      const msPerDay = 24 * 60 * 60 * 1000
      const diffDays = Math.round((startOfDay(expected) - startOfDay(new Date())) / msPerDay)

      if (diffDays > 0) {
        return { text: t('orders.arrivesIn', { count: diffDays }), className: 'info' }
      }
      if (diffDays === 0) {
        return { text: t('orders.arrivesToday'), className: 'success' }
      }
      return { text: t('orders.overdue', { count: Math.abs(diffDays) }), className: 'danger' }
    }

    const getOrderStatusClass = (status) => {
      const statusMap = {
        'Delivered': 'success',
        'Shipped': 'info',
        'Processing': 'warning',
        'Backordered': 'danger'
      }
      return statusMap[status] || 'info'
    }

    const formatDate = (dateString) => {
      const { currentLocale } = useI18n()
      const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
      return new Date(dateString).toLocaleDateString(locale, {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    onMounted(loadOrders)

    return {
      t,
      loading,
      error,
      orders,
      submittedOrders,
      getOrdersByStatus,
      getOrderStatusClass,
      formatDate,
      formatLeadTime,
      getArrivalInfo,
      currencySymbol,
      translateProductName,
      translateCustomerName
    }
  }
}
</script>

<style scoped>
/* Fixed table layout to prevent column shifting */
.orders-table {
  table-layout: fixed;
  width: 100%;
}

/* Column widths */
.col-order-number {
  width: 130px;
}

.col-customer {
  width: 180px;
}

.col-items {
  width: 200px;
}

.col-status {
  width: 130px;
}

.col-date {
  width: 140px;
}

.col-value {
  width: 120px;
}

/* Items details styling */
.items-details {
  position: relative;
}

.items-summary {
  cursor: pointer;
  color: #3b82f6;
  font-weight: 500;
  list-style: none;
  user-select: none;
  display: inline-block;
}

.items-summary::-webkit-details-marker {
  display: none;
}

.items-summary::before {
  content: '▶';
  display: inline-block;
  margin-right: 0.375rem;
  font-size: 0.75rem;
  transition: transform 0.2s;
}

.items-details[open] .items-summary::before {
  transform: rotate(90deg);
}

.items-summary:hover {
  color: #2563eb;
  text-decoration: underline;
}

/* Dropdown container */
.items-dropdown {
  position: absolute;
  top: 100%;
  left: 0;
  margin-top: 0.5rem;
  background: white;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
  padding: 0.75rem;
  z-index: 10;
  min-width: 300px;
  max-width: 400px;
}

.item-entry {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 0.5rem;
  border-bottom: 1px solid #f1f5f9;
}

.item-entry:last-child {
  border-bottom: none;
}

.item-name {
  font-size: 0.875rem;
  font-weight: 500;
  color: #0f172a;
}

.item-meta {
  font-size: 0.813rem;
  color: #64748b;
}

/* Submitted Orders */
.card-description {
  margin: -0.5rem 0 1rem;
  font-size: 0.875rem;
  color: #64748b;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
  font-size: 0.875rem;
}

.submitted-list {
  display: flex;
  flex-direction: column;
  gap: 0.875rem;
}

.submitted-order {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 1rem;
}

.submitted-order-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.submitted-order-id {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  font-size: 0.938rem;
  color: #0f172a;
}

.submitted-order-value {
  font-size: 1rem;
  font-weight: 700;
  color: #0f172a;
}

.submitted-order-meta {
  display: flex;
  align-items: center;
  gap: 1rem;
  flex-wrap: wrap;
  margin-top: 0.625rem;
  font-size: 0.813rem;
  color: #64748b;
}

.meta-item {
  white-space: nowrap;
}

.submitted-items-details {
  margin-top: 0.75rem;
}

.submitted-items-dropdown {
  position: static;
  margin-top: 0.5rem;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  overflow-x: auto;
}

.submitted-items-table {
  width: 100%;
  border-collapse: collapse;
}

.submitted-items-table th {
  text-align: left;
  padding: 0.5rem 0.75rem;
  font-weight: 600;
  color: #475569;
  font-size: 0.75rem;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
}

.submitted-items-table td {
  padding: 0.5rem 0.75rem;
  border-top: 1px solid #f1f5f9;
  color: #334155;
  font-size: 0.875rem;
}
</style>
