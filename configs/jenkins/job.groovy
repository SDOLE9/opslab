// Jenkins 首次启动自动创建 freestyle 作业：opslab-deploy
// 幂等：作业已存在则跳过
import jenkins.model.*
import hudson.model.*
import hudson.tasks.*

def jenkins = Jenkins.get()

if (jenkins.getItem("opslab-deploy") == null) {
    def job = jenkins.createProject(FreeStyleProject.class, "opslab-deploy")
    job.setDescription(
        "OpsLab Inspector 自动构建发布\n" +
        "流程：从本地 Git 镜像(/srv/git/opslab.git)拉代码 → 语法检查(venv Python 3.9) → " +
        "发布到 app01/app02（release 目录 + current 软链切换）→ 健康检查(/login 200) → 任一节点失败自动回滚")
    // 构建脚本在 /opt/jenkins/scripts/（部署时放好），内部自行 clone 与发布
    job.getBuildersList().add(new Shell("bash /opt/jenkins/scripts/jenkins-ci-build.sh"))
    job.save()
    println "[init.groovy] 已创建作业 opslab-deploy"
} else {
    println "[init.groovy] 作业 opslab-deploy 已存在，跳过"
}
