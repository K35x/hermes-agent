import type { BillingStepUpVerificationPayload } from '@hermes/shared/gateway-events'

import { t } from '../i18n/runtime.js'

// Links the headless gateway needs the user to open in a browser: it cannot open one or print
// where the user sees it, so the TUI shows the link (clickable/copyable) and opens it itself.

type Sys = (text: string) => void
type OpenUrl = (url: string) => unknown

/**
 * `billing.step_up.verification`: the billing step-up device flow. The event arrives while the
 * billing.step_up RPC is still polling (and may outlive its 120s timeout), so the link, not the
 * RPC result, is the source of truth.
 */
export function createBillingVerificationPresenter(
  sys: Sys,
  openExternalUrl: OpenUrl
): (payload: BillingStepUpVerificationPayload | undefined) => void {
  return payload => {
    const url = payload?.verification_url

    if (!url) {
      return
    }

    sys(t('gatewayMsg.billing.openLinkRemoteSpending'))
    sys(url)

    if (payload.user_code) {
      sys(t('gatewayMsg.billing.enterCode', payload.user_code))
    }

    void openExternalUrl(url)
  }
}
