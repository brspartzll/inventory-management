<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else>
      <div class="card budget-card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.budget.title') }}</h3>
          <span class="budget-amount">{{ formatMoney(budget) }}</span>
        </div>
        <div class="slider-row">
          <span class="slider-bound">{{ formatMoney(BUDGET_MIN) }}</span>
          <input
            type="range"
            class="budget-slider"
            :min="BUDGET_MIN"
            :max="BUDGET_MAX"
            :step="BUDGET_STEP"
            :style="sliderFill"
            :aria-label="t('restocking.budget.label')"
            v-model.number="budget"
          >
          <span class="slider-bound">{{ formatMoney(BUDGET_MAX) }}</span>
        </div>
        <p class="slider-hint">{{ t('restocking.budget.hint') }}</p>
      </div>

      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.stats.budget') }}</div>
          <div class="stat-value">{{ formatMoney(budget) }}</div>
        </div>
        <div class="stat-card info">
          <div class="stat-label">{{ t('restocking.stats.allocated') }}</div>
          <div class="stat-value">{{ formatMoney(allocatedTotal) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">{{ t('restocking.stats.remaining') }}</div>
          <div class="stat-value">{{ formatMoney(remainingBudget) }}</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">{{ t('restocking.stats.itemsFunded') }}</div>
          <div class="stat-value">{{ fundedLines.length }} / {{ allocatedLines.length }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">{{ t('restocking.stats.coverage') }}</div>
          <div class="stat-value">{{ coveragePercent }}%</div>
        </div>
      </div>

      <div v-if="submittedOrder" class="submit-banner">
        <div class="submit-banner-text">
          {{ t('restocking.submitted', {
            orderNumber: submittedOrder.order_number,
            count: submittedOrder.items.length,
            total: formatMoney(submittedOrder.total_value),
            date: formatDate(submittedOrder.expected_delivery)
          }) }}
        </div>
        <router-link to="/orders" class="submit-banner-link">
          {{ t('restocking.viewInOrders') }}
        </router-link>
      </div>

      <div v-if="submitError" class="error">{{ submitError }}</div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">
            {{ t('restocking.recommendations') }} ({{ allocatedLines.length }})
          </h3>
          <button
            class="place-order-btn"
            :disabled="!fundedLines.length || submitting"
            @click="placeOrder"
          >
            {{ submitting ? t('restocking.submitting') : t('restocking.placeOrder') }}
          </button>
        </div>

        <p class="method-note">{{ t('restocking.method') }}</p>

        <div v-if="!allocatedLines.length" class="empty-state">
          {{ t('restocking.emptyRecommendations') }}
        </div>
        <div v-else>
          <div v-if="!fundedLines.length" class="inline-note warn">
            {{ t('restocking.noneFunded') }}
          </div>
          <div v-else-if="fundedLines.length === allocatedLines.length" class="inline-note ok">
            {{ t('restocking.allFunded') }}
          </div>

          <div class="table-container">
            <table class="restock-table">
              <thead>
                <tr>
                  <th class="col-rank">{{ t('restocking.table.rank') }}</th>
                  <th class="col-sku">{{ t('restocking.table.sku') }}</th>
                  <th class="col-name">{{ t('restocking.table.itemName') }}</th>
                  <th class="col-trend">{{ t('restocking.table.trend') }}</th>
                  <th class="col-num">{{ t('restocking.table.shortfall') }}</th>
                  <th class="col-num">{{ t('restocking.table.unitCost') }}</th>
                  <th class="col-num">{{ t('restocking.table.quantity') }}</th>
                  <th class="col-num">{{ t('restocking.table.lineTotal') }}</th>
                  <th class="col-lead">{{ t('restocking.table.leadTime') }}</th>
                  <th class="col-status">{{ t('restocking.table.status') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="line in allocatedLines"
                  :key="line.item_sku"
                  :class="{ unfunded: !line.funded }"
                >
                  <td class="col-rank">{{ line.rank }}</td>
                  <td class="col-sku"><strong>{{ line.item_sku }}</strong></td>
                  <td class="col-name">{{ translateProductName(line.item_name) }}</td>
                  <td class="col-trend">
                    <span :class="['badge', line.trend]">{{ t(`trends.${line.trend}`) }}</span>
                  </td>
                  <td class="col-num">{{ line.shortfall.toLocaleString() }}</td>
                  <td class="col-num">{{ formatMoneyPrecise(line.unit_cost) }}</td>
                  <td class="col-num">{{ line.shortfall.toLocaleString() }}</td>
                  <td class="col-num"><strong>{{ formatMoney(line.lineTotal) }}</strong></td>
                  <td class="col-lead">{{ t('restocking.days', { count: line.lead_time_days }) }}</td>
                  <td class="col-status">
                    <span :class="['badge', line.funded ? 'success' : 'danger']">
                      {{ line.funded ? t('restocking.funded') : t('restocking.notFunded') }}
                    </span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, onMounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrency, formatCurrencyWithDecimals } from '../utils/currency'

// Budget bounds are scaled to the fixture data: covering every forecast shortfall
// costs roughly $13K, so the range spans "funds nothing" to "funds everything".
const BUDGET_MIN = 0
const BUDGET_MAX = 25000
const BUDGET_STEP = 100

// Rising demand is funded before flat demand, and falling demand last.
const TREND_PRIORITY = {
  increasing: 0,
  stable: 1,
  decreasing: 2
}

export default {
  name: 'Restocking',
  setup() {
    const { t, currentCurrency, currentLocale, translateProductName } = useI18n()

    const loading = ref(true)
    const error = ref(null)
    const forecasts = ref([])
    const budget = ref(8000)
    const submitting = ref(false)
    const submitError = ref(null)
    const submittedOrder = ref(null)

    const loadForecasts = async () => {
      try {
        loading.value = true
        error.value = null
        forecasts.value = await api.getDemandForecasts()
      } catch (err) {
        error.value = 'Failed to load demand forecasts: ' + err.message
      } finally {
        loading.value = false
      }
    }

    // Candidate lines, most urgent first. Quantity to buy is the forecast shortfall.
    const rankedLines = computed(() => {
      return forecasts.value
        .map(forecast => {
          const shortfall = Math.max(0, forecast.forecasted_demand - forecast.current_demand)
          return {
            ...forecast,
            shortfall,
            // Held in cents so the greedy pass below cannot drift past the budget.
            lineTotalCents: Math.round(shortfall * forecast.unit_cost * 100)
          }
        })
        // A forecast at or below current demand has nothing to cover, so it is never
        // a restock candidate no matter how large the budget is.
        .filter(line => line.shortfall > 0)
        .sort((a, b) => {
          const trendGap = (TREND_PRIORITY[a.trend] ?? 99) - (TREND_PRIORITY[b.trend] ?? 99)
          // Within one trend tier, cheapest unit cost first so a fixed budget funds
          // as many shortfalls as it can.
          return trendGap !== 0 ? trendGap : a.unit_cost - b.unit_cost
        })
    })

    // Greedy fill: fund each line in full or skip it entirely. A line that does not
    // fit does not stop the walk, so cheaper lines below it can still be funded.
    const allocatedLines = computed(() => {
      let remainingCents = Math.round(budget.value * 100)

      return rankedLines.value.map((line, index) => {
        const funded = line.lineTotalCents <= remainingCents
        if (funded) {
          remainingCents -= line.lineTotalCents
        }
        return {
          ...line,
          rank: index + 1,
          lineTotal: line.lineTotalCents / 100,
          funded
        }
      })
    })

    const fundedLines = computed(() => allocatedLines.value.filter(line => line.funded))

    const allocatedTotal = computed(() => {
      const cents = fundedLines.value.reduce((sum, line) => sum + line.lineTotalCents, 0)
      return cents / 100
    })

    const remainingBudget = computed(() => budget.value - allocatedTotal.value)

    // Share of forecast shortfall units this budget actually covers.
    const coveragePercent = computed(() => {
      const totalUnits = rankedLines.value.reduce((sum, line) => sum + line.shortfall, 0)
      if (!totalUnits) return 0
      const fundedUnits = fundedLines.value.reduce((sum, line) => sum + line.shortfall, 0)
      return Math.round((fundedUnits / totalUnits) * 100)
    })

    // Paints the track left of the thumb, since range inputs cannot do it in CSS alone.
    const sliderFill = computed(() => {
      const pct = ((budget.value - BUDGET_MIN) / (BUDGET_MAX - BUDGET_MIN)) * 100
      return {
        background: `linear-gradient(to right, #0f172a 0%, #0f172a ${pct}%, #e2e8f0 ${pct}%, #e2e8f0 100%)`
      }
    })

    const formatMoney = (amount) => formatCurrency(amount, currentCurrency.value)
    const formatMoneyPrecise = (amount) => formatCurrencyWithDecimals(amount, currentCurrency.value, 2)

    const formatDate = (dateString) => {
      const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
      return new Date(dateString).toLocaleDateString(locale, {
        year: 'numeric',
        month: 'short',
        day: 'numeric'
      })
    }

    const placeOrder = async () => {
      if (!fundedLines.value.length) return

      try {
        submitting.value = true
        submitError.value = null
        submittedOrder.value = await api.createRestockOrder({
          budget: budget.value,
          items: fundedLines.value.map(line => ({
            sku: line.item_sku,
            name: line.item_name,
            quantity: line.shortfall,
            unit_cost: line.unit_cost,
            lead_time_days: line.lead_time_days,
            category: line.category,
            warehouse: line.warehouse
          }))
        })
      } catch (err) {
        const detail = err.response && err.response.data ? err.response.data.detail : err.message
        submitError.value = `${t('restocking.submitFailed')}: ${detail}`
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadForecasts)

    return {
      t,
      BUDGET_MIN,
      BUDGET_MAX,
      BUDGET_STEP,
      loading,
      error,
      budget,
      submitting,
      submitError,
      submittedOrder,
      allocatedLines,
      fundedLines,
      allocatedTotal,
      remainingBudget,
      coveragePercent,
      sliderFill,
      formatMoney,
      formatMoneyPrecise,
      formatDate,
      placeOrder,
      translateProductName
    }
  }
}
</script>

<style scoped>
.budget-card {
  margin-bottom: 1.5rem;
}

.budget-amount {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
  font-variant-numeric: tabular-nums;
}

.slider-row {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin-top: 0.5rem;
}

.slider-bound {
  font-size: 0.813rem;
  color: #64748b;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.budget-slider {
  flex: 1;
  -webkit-appearance: none;
  appearance: none;
  height: 6px;
  border-radius: 3px;
  outline: none;
  cursor: pointer;
}

.budget-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #ffffff;
  border: 2px solid #0f172a;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.2);
}

.budget-slider::-moz-range-thumb {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #ffffff;
  border: 2px solid #0f172a;
  cursor: pointer;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.2);
}

.budget-slider:focus-visible::-webkit-slider-thumb {
  box-shadow: 0 0 0 4px rgba(59, 130, 246, 0.3);
}

.slider-hint {
  margin: 0.75rem 0 0;
  font-size: 0.813rem;
  color: #64748b;
}

.place-order-btn {
  padding: 0.625rem 1.25rem;
  background: #0f172a;
  color: #ffffff;
  border: none;
  border-radius: 6px;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s ease;
}

.place-order-btn:hover:not(:disabled) {
  background: #1e293b;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.method-note {
  margin: 0 0 1rem;
  font-size: 0.813rem;
  color: #64748b;
}

.inline-note {
  padding: 0.75rem 1rem;
  border-radius: 6px;
  font-size: 0.875rem;
  margin-bottom: 1rem;
}

.inline-note.warn {
  background: #fefce8;
  border: 1px solid #fef08a;
  color: #a16207;
}

.inline-note.ok {
  background: #f0fdf4;
  border: 1px solid #dcfce7;
  color: #15803d;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
  font-size: 0.875rem;
}

.submit-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 1rem 1.25rem;
  margin-bottom: 1.5rem;
  background: #f0fdf4;
  border: 1px solid #dcfce7;
  border-radius: 8px;
}

.submit-banner-text {
  font-size: 0.875rem;
  color: #15803d;
  font-weight: 500;
}

.submit-banner-link {
  font-size: 0.875rem;
  font-weight: 600;
  color: #15803d;
  text-decoration: none;
  white-space: nowrap;
}

.submit-banner-link:hover {
  text-decoration: underline;
}

.restock-table {
  table-layout: fixed;
  width: 100%;
}

.col-rank {
  width: 44px;
  color: #64748b;
  font-variant-numeric: tabular-nums;
}

.col-sku {
  width: 96px;
}

.col-trend {
  width: 110px;
}

.col-num {
  width: 104px;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.col-lead {
  width: 100px;
}

.col-status {
  width: 116px;
}

/* Unfunded lines stay visible so the budget cutoff is legible, but recede. */
.unfunded {
  color: #94a3b8;
}

.unfunded .col-sku strong,
.unfunded .col-num strong {
  font-weight: 500;
  color: #94a3b8;
}
</style>
