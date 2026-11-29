
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

android {
    namespace = "com.example.niftyaitrader"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.example.niftyaitrader"
        minSdk = 24
        targetSdk = 35

        versionCode = 74
        versionName = "7.3.0-alpha1"

        val backendUrl = (
            project.findProperty("API_BASE_URL") as String?
        )?.takeIf { it.isNotBlank() }
            ?: "https://nifty-ai-trader-pro.onrender.com"

        buildConfigField(
            "String",
            "API_BASE_URL",
            "\"${backendUrl.trimEnd('/')}\""
        )
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation(platform("androidx.compose:compose-bom:2024.10.01"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
