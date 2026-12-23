pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode = RepositoriesMode.FAIL_ON_PROJECT_REPOS
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "piko-celular"

include(":nucleo")
// O núcleo compila e se testa em qualquer computador. O aplicativo precisa do SDK do Android.
if (System.getenv("ANDROID_HOME") != null || file("local.properties").exists()) {
    include(":app")
    include(":mentira")
}
