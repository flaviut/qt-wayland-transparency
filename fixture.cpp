// Copyright (C) 2026 Flaviu Tamas
// SPDX-License-Identifier: BSD-3-Clause

#include <QApplication>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QOpenGLFunctions>
#include <QOpenGLWidget>
#include <QPainter>
#include <QSaveFile>
#include <QTimer>
#include <QWindow>

enum class Opacity { Opaque, Translucent };
enum class Order { Normal, OnTop };
enum class Alpha { Zero, Half, One };

struct Case {
    const char *name;
    Opacity opacity;
    Order order;
    Alpha alpha;
};

static constexpr Case cases[] = {
    { "opaque-normal-zero", Opacity::Opaque, Order::Normal, Alpha::Zero },
    { "opaque-normal-half", Opacity::Opaque, Order::Normal, Alpha::Half },
    { "opaque-normal-one", Opacity::Opaque, Order::Normal, Alpha::One },
    { "opaque-stacked-half", Opacity::Opaque, Order::OnTop, Alpha::Half },
    { "translucent-normal-half", Opacity::Translucent, Order::Normal, Alpha::Half },
    { "translucent-stacked-half", Opacity::Translucent, Order::OnTop, Alpha::Half }
};

static void writeJson(const QString &path, const QJsonObject &object)
{
    QSaveFile file(path);
    if (!file.open(QIODevice::WriteOnly)) {
        qFatal("Cannot write test status");
    }

    file.write(QJsonDocument(object).toJson());
    file.commit();
}

class Scene : public QOpenGLWidget, private QOpenGLFunctions
{
public:
    Scene(const Case &testCase, QWidget *parent) : QOpenGLWidget(parent), m_case(testCase)
    {
        setAttribute(Qt::WA_AlwaysStackOnTop, m_case.order == Order::OnTop);
    }

    void setFrame(int frame)
    {
        m_frame = frame;
        update();
    }

    QJsonObject info() const
    {
        return m_info;
    }

private:
    void initializeGL() override
    {
        initializeOpenGLFunctions();
        m_info = {
            { "renderer", reinterpret_cast<const char *>(glGetString(GL_RENDERER)) },
            { "gl_version", reinterpret_cast<const char *>(glGetString(GL_VERSION)) },
            { "qt_version", QT_VERSION_STR },
            { "platform", QGuiApplication::platformName() }
        };
    }

    void paintGL() override
    {
        // Clear every frame so retained pixels can only come from composition.
        glDisable(GL_SCISSOR_TEST);
        const float clearAlpha = m_case.opacity == Opacity::Opaque && m_case.order == Order::Normal ? 1 : 0;
        const QColor background = palette().color(QPalette::Window);
        glClearColor(background.redF() * clearAlpha, background.greenF() * clearAlpha,
                     background.blueF() * clearAlpha, clearAlpha);
        glClear(GL_COLOR_BUFFER_BIT);

        float alpha = 0.5f;
        if (m_case.alpha == Alpha::Zero) {
            alpha = 0;
        }
        if (m_case.alpha == Alpha::One) {
            alpha = 1;
        }

        // Normal translucent output goes directly to Wayland's premultiplied buffer.
        const float factor = m_case.opacity == Opacity::Translucent && m_case.order == Order::Normal ? alpha : 1;
        const int x = m_frame == 2 ? 128 : 64;
        glEnable(GL_SCISSOR_TEST);
        glScissor(x, height() - 96 - 128, 128, 128);
        glClearColor(64.0f / 255 * factor, 96.0f / 255 * factor, 32.0f / 255 * factor, alpha);
        glClear(GL_COLOR_BUFFER_BIT);
        glDisable(GL_SCISSOR_TEST);
    }

    Case m_case;
    int m_frame = 0;
    QJsonObject m_info;
};

class Window : public QWidget
{
public:
    Window(const Case &testCase, const QString &directory)
        : m_scene(testCase, this), m_directory(directory)
    {
        setWindowTitle(QString::fromLatin1(testCase.name));
        setAttribute(Qt::WA_TranslucentBackground, testCase.opacity == Opacity::Translucent);
        resize(672, 480);

        connect(&m_scene, &QOpenGLWidget::frameSwapped, this, [this] {
            QJsonObject status = m_scene.info();
            status.insert("frame", m_frame);
            status.insert("width", width());
            status.insert("height", height());
            status.insert("requested_alpha", windowHandle()->requestedFormat().alphaBufferSize());
            status.insert("actual_alpha", windowHandle()->format().alphaBufferSize());
            status.insert("frame_top", windowHandle()->frameMargins().top());
            writeJson(m_directory + "/presented.json", status);
        });
    }

    void setFrame(int frame)
    {
        m_frame = frame;
        if (frame == 4) {
            resize(704, 512);
        }

        show();
        m_scene.setFrame(frame);
        update();
    }

private:
    void resizeEvent(QResizeEvent *) override
    {
        m_scene.setGeometry(16, 48, width() - 32, height() - 96);
    }

    void paintEvent(QPaintEvent *) override
    {
        QPainter painter(this);
        // The fixed marker locates the client area; bits identify the displayed frame.
        const QColor marker[] = { Qt::magenta, Qt::cyan, Qt::yellow, Qt::black };
        for (int i = 0; i < 4; ++i) {
            painter.fillRect(16 + i * 8, 16, 8, 8, marker[i]);
        }
        for (int i = 0; i < 4; ++i) {
            painter.fillRect(56 + i * 8, 16, 8, 8, m_frame & (1 << i) ? Qt::white : Qt::black);
        }
    }

    Scene m_scene;
    QString m_directory;
    int m_frame = 0;
};

class Control : public QObject
{
public:
    Control(Window *window, const QString &directory) : m_window(window), m_directory(directory)
    {
        connect(&m_timer, &QTimer::timeout, this, [this] { poll(); });
        m_timer.start(50);
    }

private:
    void poll()
    {
        QFile file(m_directory + "/command");
        if (!file.open(QIODevice::ReadOnly)) {
            return;
        }

        bool ok = false;
        const int frame = file.readAll().trimmed().toInt(&ok);
        if (!ok || frame == m_frame) {
            return;
        }
        m_frame = frame;
        if (frame < 0) {
            QApplication::quit();
            return;
        }

        m_window->setFrame(frame);
    }

    Window *m_window;
    QString m_directory;
    QTimer m_timer;
    int m_frame = -1;
};

int main(int argc, char **argv)
{
    QApplication app(argc, argv);
    if (argc != 3) {
        qFatal("Usage: transparency-fixture CASE STATE-DIRECTORY");
    }

    const Case *testCase = nullptr;
    for (const auto &candidate : cases) {
        if (QString::fromLocal8Bit(argv[1]) == QLatin1String(candidate.name)) {
            testCase = &candidate;
            break;
        }
    }
    if (!testCase) {
        qFatal("Unknown test case");
    }

    const QString directory = QString::fromLocal8Bit(argv[2]);
    Window window(*testCase, directory);
    Control control(&window, directory);
    QTimer::singleShot(0, &app, [&] { writeJson(directory + "/ready.json", { { "ready", true } }); });
    return app.exec();
}
