import os
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

APP_URL = os.getenv("APP_URL", "http://localhost:8000")


def test_homepage_and_microservices_health_badges(driver):
    """Verify storefront loads and all backend microservices + PostgreSQL report healthy."""
    driver.get(APP_URL)
    wait = WebDriverWait(driver, 15)

    title = wait.until(EC.visibility_of_element_located((By.CSS_SELECTOR, '[data-testid="app-title"]')))
    assert "ShopPulse" in title.text

    wait.until(EC.text_to_be_present_in_element((By.ID, "health-catalog"), "Healthy"))
    wait.until(EC.text_to_be_present_in_element((By.ID, "health-orders"), "Healthy"))
    wait.until(EC.text_to_be_present_in_element((By.ID, "health-db"), "Connected"))

    version_badge = driver.find_element(By.ID, "app-version").text
    assert version_badge.startswith("v")


def test_default_catalog_products_loaded(driver):
    """Verify PostgreSQL seeded catalog products render in the UI table."""
    driver.get(APP_URL)
    wait = WebDriverWait(driver, 15)

    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#products-tbody tr")) >= 4)
    rows = driver.find_elements(By.CSS_SELECTOR, "#products-tbody tr")
    assert len(rows) >= 4
    table_text = driver.find_element(By.ID, "products-table").text
    assert "SP-K8S-001" in table_text
    assert "CloudEdge Mechanical Keyboard" in table_text


def test_add_product_and_search_workflow(driver):
    """Validate creating a new product via UI form, searching it, and verifying persistence."""
    driver.get(APP_URL)
    wait = WebDriverWait(driver, 15)
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#products-tbody tr")) >= 4)

    unique_sku = f"SP-SEL-{int(time.time()) % 100000}"
    driver.find_element(By.ID, "prod-sku").send_keys(unique_sku)
    driver.find_element(By.ID, "prod-name").send_keys("Selenium Smart Switch")
    cat_input = driver.find_element(By.ID, "prod-category")
    cat_input.clear()
    cat_input.send_keys("Networking")
    driver.find_element(By.ID, "prod-price").send_keys("89.50")
    stock_input = driver.find_element(By.ID, "prod-stock")
    stock_input.clear()
    stock_input.send_keys("12")
    driver.find_element(By.ID, "submit-product-btn").click()

    banner = wait.until(EC.visibility_of_element_located((By.ID, "alert-banner")))
    assert "success" in banner.get_attribute("class")
    assert unique_sku in banner.text

    # Search for the newly added product
    driver.find_element(By.ID, "search-input").send_keys(unique_sku)
    driver.find_element(By.ID, "search-btn").click()
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#products-tbody tr")) == 1)
    assert "Selenium Smart Switch" in driver.find_element(By.ID, "products-tbody").text

    # Reset search and verify persistence after full reload
    driver.find_element(By.ID, "reset-search-btn").click()
    driver.refresh()
    wait.until(lambda d: unique_sku in d.find_element(By.ID, "products-table").text)


def test_place_order_updates_stock_and_persists(driver):
    """Validate end-to-end order workflow across frontend -> order-service -> catalog-service -> DB."""
    driver.get(APP_URL)
    wait = WebDriverWait(driver, 15)
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#products-tbody tr")) >= 4)

    stock_cell = driver.find_element(By.CSS_SELECTOR, '[data-testid="stock-SP-K8S-001"]')
    initial_stock = int(stock_cell.text.strip())

    driver.find_element(By.ID, "order-customer").send_keys("Usman Farooq")
    product_select = Select(driver.find_element(By.ID, "order-product"))
    product_select.select_by_index(0)  # SP-K8S-001
    qty_input = driver.find_element(By.ID, "order-quantity")
    qty_input.clear()
    qty_input.send_keys("2")
    driver.find_element(By.ID, "submit-order-btn").click()

    banner = wait.until(EC.visibility_of_element_located((By.ID, "alert-banner")))
    assert "success" in banner.get_attribute("class")
    assert "confirmed for Usman Farooq" in banner.text

    # Confirm stock decremented by 2 and order appears in Orders table
    wait.until(
        lambda d: int(d.find_element(By.CSS_SELECTOR, '[data-testid="stock-SP-K8S-001"]').text.strip())
        == initial_stock - 2
    )
    orders_text = driver.find_element(By.ID, "orders-table").text
    assert "Usman Farooq" in orders_text
    assert "CONFIRMED" in orders_text

    # Reload browser to verify PostgreSQL persistence
    driver.refresh()
    wait.until(lambda d: "Usman Farooq" in d.find_element(By.ID, "orders-table").text)


def test_order_insufficient_stock_shows_error_alert(driver):
    """Validate graceful UI error handling when ordering more units than available stock."""
    driver.get(APP_URL)
    wait = WebDriverWait(driver, 15)
    wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#products-tbody tr")) >= 4)

    # Create a low-stock product (stock = 1)
    low_sku = f"SP-LOW-{int(time.time()) % 100000}"
    driver.find_element(By.ID, "prod-sku").send_keys(low_sku)
    driver.find_element(By.ID, "prod-name").send_keys("Limited Edition GPU")
    driver.find_element(By.ID, "prod-price").send_keys("999.00")
    stock_input = driver.find_element(By.ID, "prod-stock")
    stock_input.clear()
    stock_input.send_keys("1")
    driver.find_element(By.ID, "submit-product-btn").click()
    wait.until(lambda d: low_sku in d.find_element(By.ID, "products-table").text)

    # Select that new product and request quantity 5
    driver.find_element(By.ID, "order-customer").send_keys("Fatima Noor")
    product_select = Select(driver.find_element(By.ID, "order-product"))
    for idx, opt in enumerate(product_select.options):
        if "Limited Edition GPU" in opt.text:
            product_select.select_by_index(idx)
            break

    qty_input = driver.find_element(By.ID, "order-quantity")
    qty_input.clear()
    qty_input.send_keys("5")
    driver.find_element(By.ID, "submit-order-btn").click()

    banner = wait.until(EC.visibility_of_element_located((By.ID, "alert-banner")))
    wait.until(lambda d: "error" in d.find_element(By.ID, "alert-banner").get_attribute("class"))
    assert "Insufficient stock" in banner.text
